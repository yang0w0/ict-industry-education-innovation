"""Real redacted S04 record regressions; no native/HTTP or old-result changes."""

import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import s04_audit_v2 as audit
import s04_pair_v2 as pair


class HeaderV2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, _, _ = pair.load_plan()
        cls.case = pair.read(pair.HERE / "S04-header-real-record.json")
        cls.folder = pair.HERE / "s04-runs/S04-20261115-01/RR"
        cls.primes = pair.read(cls.folder / "primes.json")
        with Path(cls.plan["files"]["inputs"]["path"]).open(encoding="utf-8-sig") as stream:
            cls.inputs = [json.loads(next(stream))]
        with Path(cls.plan["files"]["labels"]["path"]).open(encoding="utf-8-sig") as stream:
            cls.labels = [json.loads(next(stream))]

    def one_record(self, native):
        # Only per-record verdict is asserted here; full1566 global replay is separate.
        with patch.object(audit, "rows", side_effect=lambda p: iter([self.case["raw"]] if Path(p).name == "profile_export_raw.jsonl" else [native])):
            return audit.audit_arm(self.folder, self.inputs, self.labels, self.primes)["records"][0]

    def test_real_public_record_without_internal_header_is_complete(self):
        headers = {k.lower(): v for k, v in self.case["native"]["trace_data"]["response_headers"].items()}
        self.assertNotIn("x-mock-stage-timing", headers)
        self.assertEqual(self.one_record(self.case["native"])["state"], "COMPLETE")

    def test_client_internal_header_leak_is_rejected(self):
        native = copy.deepcopy(self.case["native"])
        native["trace_data"]["response_headers"]["X-Mock-Stage-Timing"] = "must-not-be-public"
        record = self.one_record(native)
        self.assertEqual(record["state"], "FAILED")
        self.assertIn("ValueError:RID_HTTP_cache_or_diagnostic_header", record["issues"])

    def test_missing_and_invalid_ON_diagnostic_still_rejected(self):
        self.assertTrue(audit.stream_facts(self.case["raw"])["wire_target"]["valid"])
        for remove in (True, False):
            raw = copy.deepcopy(self.case["raw"])
            seen = 0
            for response in raw["responses"]:
                for packet in response["packets"]:
                    if packet["value"] == "[DONE]":
                        continue
                    value = json.loads(packet["value"])
                    if "mock_diagnostic" in value:
                        seen += 1
                        if remove:
                            value.pop("mock_diagnostic")
                        else:
                            value["mock_diagnostic"]["output_work_units"] = 64
                        packet["value"] = json.dumps(value)
            self.assertEqual(seen, 1)
            with self.assertRaises(ValueError):
                audit.stream_facts(raw)

    def test_only_one_predicate_and_four_entry_references_changed(self):
        before = (pair.HERE / "s04_audit.py").read_text(encoding="utf-8-sig")
        expected = before.replace('or not headers.get("x-mock-stage-timing"):', 'or "x-mock-stage-timing" in headers:')
        self.assertEqual(expected, (pair.HERE / "s04_audit_v2.py").read_text(encoding="utf-8-sig"))
        before = (pair.HERE / "s04_pair.py").read_text(encoding="utf-8-sig")
        for old, new in (("from s04_audit import", "from s04_audit_v2 import"), ("s04-plan-v1.json", "s04-plan-v2.json"), ("s04-bindings-v1.json", "s04-bindings-v2.json"), ('HERE / "s04_audit.py"', 'HERE / "s04_audit_v2.py"')):
            before = before.replace(old, new)
        self.assertEqual(before, (pair.HERE / "s04_pair_v2.py").read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    unittest.main()
