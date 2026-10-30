"""Separate dispatch identities, response IDs, server evidence and performance gates."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

import runtime_evidence as evidence
from diagnose_gateway_runtime import classify_transport_error
from run_gateway_output_control import version_check


class IdentityAudit(unittest.TestCase):
    def row(self, index=1, **changes):
        return {**dict(run_id="run", trace_index=str(index), request_id=f"response-{index}",
            client_attempts="1", status_code="200", request_state="completed", response_complete="true",
            warmup="false", in_flight="false", error=""), **changes}

    def audit(self, rows, expected=(1, 2), manifest_run="run"):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"requests.csv"
            fields = sorted({key for row in rows for key in row})
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            Path(str(path)+".manifest.json").write_text(json.dumps(
                dict(run_id=manifest_run, measured_trace_ids=list(expected))), encoding="utf-8")
            return evidence.request_audit(path, list(expected), require_manifest=True)

    def test_refusal_missing_response_id_keeps_local_audit_and_failure_count(self):
        rows = [self.row(1), self.row(2, request_id="", status_code="0", request_state="failed",
                       response_complete="false", error="dial tcp: connectex: actively refused")]
        result = self.audit(rows)
        self.assertTrue(result["local"]["ok"])
        self.assertTrue(result["response_ids"]["ok"])
        self.assertTrue(result["auditable"])
        self.assertFalse(result["performance"]["zero_failure_pass"])
        self.assertFalse(result["all_successful"])
        self.assertEqual(result["performance"]["transport_errors"], {"connection_refused": 1})
        self.assertEqual(result["performance"]["failed_requests"], 1)
        self.assertEqual(result["unique_request_ids"], 1)
        self.assertEqual(rows[1]["request_id"], "")

    def test_duplicate_missing_and_extra_local_identities_fail(self):
        variants = ([self.row(1), self.row(1, request_id="other")],
                    [self.row(1)], [self.row(1), self.row(3)],
                    [self.row(1), self.row(2, run_id="")],
                    [self.row(1), self.row(2, run_id="different-run")])
        for rows in variants:
            with self.subTest(rows=rows):
                self.assertFalse(self.audit(rows)["local"]["ok"])

    def test_no_dispatch_and_unfinished_requests_fail(self):
        for change in (dict(client_attempts="0", request_state="not_dispatched_cancelled"),
                       dict(request_state="in_flight", in_flight="true")):
            with self.subTest(change=change):
                self.assertFalse(self.audit([self.row(1), self.row(2, **change)])["local"]["ok"])

    def test_duplicate_response_id_fails_independent_of_local_identity(self):
        result = self.audit([self.row(1), self.row(2, request_id="response-1")])
        self.assertTrue(result["local"]["ok"])
        self.assertFalse(result["response_ids"]["ok"])
        self.assertEqual(result["response_ids"]["duplicate_nonempty_response_id_rows"], 1)

    def test_http_response_missing_expected_id_is_not_exempt(self):
        result = self.audit([self.row(1), self.row(2, status_code="503", request_id="", request_state="failed")])
        self.assertTrue(result["local"]["ok"])
        self.assertFalse(result["response_ids"]["ok"])
        self.assertEqual(result["response_ids"]["http_missing_response_id_rows"], 1)

    def test_status_zero_with_response_id_is_reported_as_contradiction(self):
        result = self.audit([self.row(1), self.row(2, status_code="0", request_state="failed")])
        self.assertFalse(result["response_ids"]["ok"])
        self.assertEqual(result["response_ids"]["no_http_with_response_id_rows"], 1)

    def test_warmup_is_excluded_by_marker_not_overlapping_trace_index(self):
        rows = [self.row(1), self.row(2), self.row(1, run_id="warm", request_id="warm-id", warmup="true")]
        result = self.audit(rows)
        self.assertTrue(result["local"]["ok"])
        self.assertEqual(result["local"]["warmup_rows_excluded"], 1)
        self.assertEqual(result["actual_csv_rows"], 2)
        self.assertEqual(result["unique_request_ids"], 2)

    def test_manifest_run_binding_and_attempt_counts_are_enforced(self):
        self.assertFalse(self.audit([self.row(1), self.row(2)], manifest_run="other")["local"]["ok"])
        result = self.audit([self.row(1), self.row(2, client_attempts="2")])
        self.assertFalse(result["local"]["ok"])
        self.assertEqual(result["local"]["total_client_attempts"], 3)
        self.assertEqual(result["local"]["multi_attempt_rows"], 1)

    def test_phase_marker_missing_fails_instead_of_silently_excluding(self):
        self.assertFalse(self.audit([self.row(1), self.row(2, warmup="")])["local"]["ok"])

    def test_status_zero_can_have_gateway_and_mock_evidence(self):
        rows = [self.row(1, request_id="", status_code="0", request_state="failed", response_complete="false")]
        gateway = [dict(request_id="server-id", trace_index=1, status=499)]
        mock = [dict(request_id="server-id", event="mock_request_stages", status="cancelled_or_incomplete")]
        result = evidence.pair_log_audit(rows, gateway, mock, isolated_trace_scope=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["status0_with_gateway_evidence"], 1)
        self.assertEqual(result["mock_paired"], 1)
        self.assertEqual(result["gateway_by_isolated_trace_index"], 1)

    def test_no_server_evidence_for_connection_refusal_is_not_required(self):
        rows = [self.row(1, request_id="", status_code="0", request_state="failed", response_complete="false")]
        result = evidence.pair_log_audit(rows, [], [], isolated_trace_scope=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["status0_gateway_unobserved"], 1)

    def test_warm_server_record_cannot_be_used_as_measured_trace_fallback(self):
        rows = [self.row(1, request_id="", status_code="0", request_state="failed", response_complete="false")]
        result = evidence.pair_log_audit(rows, [dict(request_id="warm-id", trace_index=1, status=200)], [],
                                         warm_ids={"warm-id"}, isolated_trace_scope=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result.get("gateway_paired", 0), 0)

    def test_connectex_is_not_synonymous_with_connection_refused(self):
        self.assertEqual(classify_transport_error("dial tcp x: connectex: i/o timeout"), "dial_timeout")
        self.assertEqual(classify_transport_error("dial tcp x: connectex: unknown issue"), "unknown")
        self.assertEqual(classify_transport_error("connection reset by peer"), "connection_reset")
        self.assertEqual(classify_transport_error("unexpected EOF"), "eof")

    def test_script_drift_is_detected_without_restoring_source(self):
        import hashlib
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root/"helper.py"
            path.write_bytes(b"old")
            protocol = dict(scripts={"helper.py": hashlib.sha256(b"old").hexdigest()})
            self.assertTrue(version_check(root, protocol)["ok"])
            path.write_bytes(b"new")
            self.assertFalse(version_check(root, protocol)["ok"])
            self.assertEqual(path.read_bytes(), b"new")


if __name__ == "__main__":
    unittest.main()
