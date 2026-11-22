import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from c64_mixed_batch import compare


SLICE_NS = 250_000_000
START_NS = 10_000_000_000
COUNTERS = ("generation_tokens", "first_output_tokens", "mtp_drafts", "mtp_draft_tokens", "mtp_accepted_tokens")


def evidence():
    replicas = [dict(port=19011 + index, gpu=index // 2, pid=9000 + index, birth_ns=1000 + index)
                for index in range(4)]
    manifest = dict(kind="manifest", schema="routecache.c64.mixed-batch.v1", start_ns=START_NS,
                    last_issue_ns=START_NS + SLICE_NS, end_ns=START_NS + 2 * SLICE_NS,
                    clock_verified=True, replicas=replicas)
    rows = []
    for replica in replicas:
        target = replica["port"] == 19011
        step_counts = ((12, 2, 4, 10, 6), (20, 0, 6, 15, 10)) if target else ((0,) * 5,) * 2
        snapshots = []
        totals = (100, 20, 16, 40, 22)
        for index in range(3):
            cut = START_NS + index * SLICE_NS
            snapshots.append(dict(cut_ns=cut, sample_ns=cut + 100_000, refresh_seq=100 + index,
                                  **dict(zip(COUNTERS, totals))))
            if index < len(step_counts):
                totals = tuple(a + b for a, b in zip(totals, step_counts[index]))
        for index in range(2):
            active = 2 if target else 0
            pending = int(target and index == 0)
            rows.append(dict(kind="slice", port=replica["port"], pid=replica["pid"], birth_ns=replica["birth_ns"],
                             start_ns=snapshots[index]["cut_ns"], end_ns=snapshots[index + 1]["cut_ns"],
                             occupancy_verified=True, active_decode_min=active, active_decode_max=active,
                             pending_first_min=pending, pending_first_max=pending, meter=dict(
                                 source="native_counter", complete=True, before=snapshots[index].copy(),
                                 after=snapshots[index + 1].copy())))
    return [manifest, *rows]


class MixedBatchTest(unittest.TestCase):
    def fixture(self, rows):
        with TemporaryDirectory() as root:
            path = Path(root) / "mixed-batch.jsonl"
            path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            return compare(path)

    def test_same_replica_post_first_pace(self):
        for source in ("native_counter", "engine_update"):
            with self.subTest(source=source):
                rows = evidence()
                for row in rows[1:]:
                    row["meter"]["source"] = source
                result = self.fixture(rows)
                self.assertEqual(result["status"], "matched_diagnostic")
                self.assertEqual(result["matches"]["matched_slices_per_phase"], 1)
                self.assertAlmostEqual(result["matches"]["steady"]["post_first_ms_per_token"], 50)
                self.assertAlmostEqual(result["matches"]["drain"]["post_first_ms_per_token"], 25)
                self.assertEqual(result["same_sibling_matches"]["matched_slices_per_phase"], 1)

    def test_old_refresh_and_reset_cannot_supply_rate(self):
        for problem in ("old_cut", "duplicate_refresh", "reset", "missing"):
            with self.subTest(problem=problem):
                rows = evidence()
                meter = rows[2]["meter"]
                if problem == "old_cut":
                    meter["after"]["cut_ns"] -= 1
                elif problem == "duplicate_refresh":
                    meter["after"]["refresh_seq"] = meter["before"]["refresh_seq"]
                elif problem == "reset":
                    meter["after"]["generation_tokens"] = 0
                else:
                    rows[2]["meter"] = None
                result = self.fixture(rows)
                self.assertEqual(result["status"], "unidentifiable")
                self.assertEqual(result["matches"]["matched_slices_per_phase"], 0)
                self.assertGreater(result["exclusions"].get("meter_invalid", 0)
                                   + result["exclusions"].get("meter_unverified", 0), 0)

    def test_same_gpu_replica_cannot_replace_main_replica(self):
        rows = evidence()
        own_drain, sibling_drain = rows[2], rows[4]
        own_drain.update(active_decode_min=0, active_decode_max=0)
        sibling_drain.update(active_decode_min=2, active_decode_max=2)
        for counter in COUNTERS:
            own_before = own_drain["meter"]["before"][counter]
            delta = own_drain["meter"]["after"][counter] - own_before
            own_drain["meter"]["after"][counter] = own_before
            sibling_drain["meter"]["after"][counter] += delta
        result = self.fixture(rows)
        self.assertEqual(result["status"], "unidentifiable")
        self.assertEqual(result["matches"]["matched_slices_per_phase"], 0)

    def test_conflicting_counters_at_same_cut_are_unidentifiable(self):
        rows = evidence()
        rows[2]["meter"]["before"]["generation_tokens"] += 1
        rows[2]["meter"]["after"]["generation_tokens"] += 1
        result = self.fixture(rows)
        self.assertEqual(result["status"], "unidentifiable")
        self.assertEqual(result["conflicting_meter_slices"], 2)

    def test_occupancy_cannot_join_across_counts_or_variable_slices(self):
        for problem in ("different_counts", "variable_occupancy", "unknown"):
            with self.subTest(problem=problem):
                rows = evidence()
                if problem == "different_counts":
                    rows[2].update(active_decode_min=3, active_decode_max=3)
                elif problem == "variable_occupancy":
                    rows[1].update(active_decode_min=2, active_decode_max=3)
                else:
                    rows[2].update(occupancy_verified=False)
                result = self.fixture(rows)
                self.assertEqual(result["status"], "unidentifiable")
                self.assertEqual(result["matches"]["matched_slices_per_phase"], 0)

    def test_sibling_exposure_has_separate_support(self):
        rows = evidence()
        rows[3].update(active_decode_min=1, active_decode_max=1)
        rows[4].update(active_decode_min=2, active_decode_max=2)
        result = self.fixture(rows)
        self.assertEqual(result["matches"]["matched_slices_per_phase"], 1)
        self.assertEqual(result["same_sibling_matches"]["matched_slices_per_phase"], 0)

    def test_zero_post_first_tokens_retains_occupancy_support(self):
        rows = evidence()
        drain_meter = rows[2]["meter"]
        for counter in COUNTERS:
            drain_meter["after"][counter] = drain_meter["before"][counter]
        result = self.fixture(rows)
        self.assertEqual(result["matches"]["matched_slices_per_phase"], 1)
        self.assertIsNone(result["matches"]["drain"]["post_first_ms_per_token"])


if __name__ == "__main__":
    unittest.main()
