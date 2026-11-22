"""Only new S07 config parse/load checks; S06v2 flow tests are reused unchanged."""

import copy
import unittest
from pathlib import Path
from unittest.mock import patch

import s07_pair as pair


class S07ConfigTests(unittest.TestCase):
    def test_strict_single_config_increment_and_reject_other_changes(self):
        plan, bindings, rr = pair.load_plan()
        self.assertEqual(len(bindings), 23)
        self.assertEqual(plan["window1024"]["only_value"], 1024)
        cfg_path = Path(plan["files"]["service_curve_config"]["path"])
        actual = pair.read(cfg_path)
        before = pair.read(pair.HERE / "s06-observed-config-v1.json")
        expected = copy.deepcopy(before)
        expected["routing"]["service_curve"]["window_samples"] = 1024
        self.assertEqual(actual, expected)
        self.assertIs(type(actual["routing"]["service_curve"]["window_samples"]), int)
        self.assertEqual(plan["files"]["rr_config"], pair.read(pair.HERE / "s06-plan-v2.json")["files"]["rr_config"])
        original_read = pair.read
        for mutation in ("window", "logging", "extra_ttl"):
            bad = copy.deepcopy(actual)
            if mutation == "window":
                bad["routing"]["service_curve"]["window_samples"] = 1023
            elif mutation == "logging":
                bad["logging"]["access_log"] = True
            else:
                bad["routing"]["service_curve"]["ttl_ms"] = 60000
            def read(path):
                return bad if Path(path) == cfg_path else original_read(path)
            with self.subTest(mutation=mutation), patch.object(pair, "read", side_effect=read):
                with self.assertRaisesRegex(ValueError, "Candidate must only change"):
                    pair.load_plan()



if __name__ == "__main__":
    unittest.main()
