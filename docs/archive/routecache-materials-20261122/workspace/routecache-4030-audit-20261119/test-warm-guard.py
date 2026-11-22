import unittest

from warm_guard import ARCHIVE, CAMPAIGNS, PORTS, compare, evaluate


class WarmGuardTest(unittest.TestCase):
    def setUp(self):
        arm = {"first_start_ns": 1_000_000_000, "last_terminal_ns": 61_000_000_000}
        self.pair = dict(pair="sample", status="PASS", arms={"D": arm, "G": arm})
        self.windows = {f"sample-{role}": {port: dict(count=0, by_kernel={}, first_warning_seconds_from_issue={})
                                           for port in PORTS} for role in "DG"}

    def test_actual_c32_false_pass(self):
        first, second = evaluate(ARCHIVE, CAMPAIGNS[0])["pairs"]
        self.assertTrue(first["original_pass_vetoed"])
        self.assertEqual(first["recorded_jit_status"], "asymmetric_in_window_jit")
        self.assertEqual(first["arms"]["D"]["definitely_inside_kernel_bins"], 28)
        self.assertEqual(second["recorded_jit_status"], "no_warning_in_archived_observer")
        self.assertEqual(second["original_pair_status"], "FAIL")

    def test_partial_capture_cannot_review_original_pass(self):
        self.windows["sample-G"].pop("19014")
        self.assertEqual(compare(self.pair, self.windows)["recorded_jit_status"], "unverified")

    def test_boundary_bin_is_retained_without_claiming_definite_jit(self):
        self.windows["sample-D"]["19011"] = dict(count=1, by_kernel={"kernel": 1},
                                                  first_warning_seconds_from_issue={"kernel": -.100})
        self.assertEqual(compare(self.pair, self.windows)["recorded_jit_status"], "warning_at_window_boundary")

    def test_inconsistent_kernel_total_rejected(self):
        self.windows["sample-D"]["19011"]["count"] = 1
        self.assertTrue(compare(self.pair, self.windows)["original_pass_vetoed"])

    def test_malformed_kernel_map_rejected(self):
        self.windows["sample-G"]["19011"]["by_kernel"] = []
        self.assertEqual(compare(self.pair, self.windows)["recorded_jit_status"], "unverified")


if __name__ == "__main__":
    unittest.main()
