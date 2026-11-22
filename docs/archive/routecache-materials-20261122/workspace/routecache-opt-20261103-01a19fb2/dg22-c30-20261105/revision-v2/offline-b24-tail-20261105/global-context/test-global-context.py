import json
import unittest

import global_context as g


class ContextTests(unittest.TestCase):
    def test_linear_quantile_not_nearest_rank(self):
        self.assertEqual(g.quantile([0, 100], .99), 99)
        self.assertIsNone(g.quantile([], .99))

    def test_missing_is_null_not_zero(self):
        self.assertEqual(g.stats([]), {"n":0,"missing":0,"mean":None,"min":None,"p50":None,"p95":None,"p99":None,"max":None})
        self.assertEqual(g.stats([None, 2])["n"],1)
        self.assertEqual(g.stats([None, 2])["missing"],1)

    def test_duplicate_or_incomplete_join_rejected(self):
        with self.assertRaises(ValueError):
            g.unique([{"id":1}, {"id":1}], "id")
        with self.assertRaises(ValueError):
            g.same_keys({1:0, 2:0}, {1:0})

    def test_start_and_completion_are_separate_boundaries(self):
        rows=[{"start_s":0, "complete_s":6}, {"start_s":4.999, "complete_s":10}]
        self.assertEqual(len(g.grouped(rows, "start_s", 5)[0]), 2)
        completed=g.grouped(rows, "complete_s", 5)
        self.assertEqual(len(completed[1]), 1)
        self.assertEqual(len(completed[2]), 1)

    def test_RSS_is_same_sample_and_identified(self):
        rows=[{"pid":1,"create_time":2,"rss":10}, {"pid":2,"create_time":3,"rss":20}]
        self.assertEqual(g.rss_sum(rows),30)
        self.assertEqual(g.rss_sum(rows, {(1,2)}),10)
        with self.assertRaises(ValueError):
            g.rss_sum(rows+[rows[0]])

    def test_real_artifacts_conserve_original_denominators_and_sources(self):
        context=g.load(g.HERE/"global-context.json")
        self.assertEqual([a["coverage"]["requests"] for a in context["arms"]],[1279,1541,1562,1346])
        self.assertEqual(context["total_native_requests"],5728)
        original=g.load(g.REPORT/"verdict.json")
        self.assertEqual(context["baseline_noise_fraction"],original["baseline_noise_fraction"])
        self.assertEqual(context["retained_baseline"],"B24")
        for arm in context["arms"]:
            n=arm["coverage"]["requests"]
            self.assertEqual(sum(b["requests_started"] for b in arm["timeline_5s"]),n)
            self.assertEqual(sum(b["requests_completed"] for b in arm["timeline_5s"]),n)
            self.assertEqual(len(arm["layout"]["workers"]),4)
            self.assertEqual(len(arm["layout"]["record_processors"]),2)
        receipt=g.load(g.HERE/"source-preservation.json")
        self.assertEqual([x["checked"] for x in receipt["frozen_bindings"]],[21,251,19])
        self.assertTrue(all(not x["mismatches"] for x in receipt["frozen_bindings"]))
        self.assertEqual(g.sha(g.HERE/"global_context.py"),receipt["analysis_script_sha256"])
        for relative,digest in receipt["source_files"].items():
            self.assertEqual(g.sha(g.BASE/relative),digest,relative)


if __name__ == "__main__":
    unittest.main(verbosity=2)
