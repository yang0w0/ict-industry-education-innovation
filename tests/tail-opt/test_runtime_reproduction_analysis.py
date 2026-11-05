"""Same-request event qualification and signed clock-proxy regression."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

import analyze_runtime_reproduction as analysis
import runtime_evidence as evidence


class ReproductionAnalysis(unittest.TestCase):
    def run_fixture(self, write_events="1"):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "measured").mkdir()
            row = dict(run_id="fixture", trace_index="1", request_id="sample", client_attempts="1", status_code="200",
                request_state="completed", response_complete="true", warmup="false", in_flight="false",
                first_visible_content_ttft_ms="20000", first_response_byte_elapsed_ns="18000000000",
                request_written_elapsed_ns="1000000", request_written_observed="true",
                first_response_byte_observed="true", request_write_events=write_events,
                first_response_byte_events="1", connection_established_observed="true",
                connection_established_unix_ns="1000000001")
            path = root / "measured/requests.csv"
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(row))
                writer.writeheader()
                writer.writerow(row)
            audit = evidence.request_audit(path, [1])
            (root / "run.json").write_text(json.dumps(dict(audit=audit, host_before={}, host_after={})), encoding="utf-8")
            record = dict(request_id="sample", status=200, first_visible_ttft_ms=5000,
                gateway_accept_return_unix_ns=1000000000, phase_segments={"queue_wait_ms": 25})
            (root / "gateway.log").write_text(json.dumps(record)+"\n", encoding="utf-8")
            (root / "runtime-samples.jsonl").write_text("", encoding="utf-8")
            (root / "load-samples.jsonl").write_text("", encoding="utf-8")
            return analysis.analyze(root, [1])

    def test_paired_long_wait_requires_unique_client_events(self):
        self.assertEqual(len(self.run_fixture()["confirmed_long_waits"]), 1)
        result = self.run_fixture("2")
        self.assertEqual(result["confirmed_long_waits"], [])
        self.assertEqual(result["invalid_client_window_rows"], 1)

    def test_negative_proxy_is_preserved_and_phase_uses_actual_units(self):
        result = self.run_fixture()
        self.assertEqual(result["signs"]["negative"], 1)
        self.assertEqual(result["signed_dial_to_accept_proxy_ms"]["min"], -0.000001)
        self.assertEqual(result["queue_wait_ms"]["p99"], 25)


if __name__ == "__main__":
    unittest.main()
