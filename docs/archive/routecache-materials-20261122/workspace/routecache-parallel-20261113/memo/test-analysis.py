"""Narrow offline checks for denominator/UNKNOWN/quantile/CPU boundaries."""
import unittest
from analyze_native import counter_delta,cpu_bounds,quantile,ratio
from extract_cpu_lanes import parse_tags


class MetricsContract(unittest.TestCase):
    def test_cpu_tags_and_missing_lanes(self):
        text=" routecache_semantic_lane: Total 2.6s\n 2s (76.92%): lookup\n 600ms (23.08%): background\n\n other: Total 9s\n 9s (100%): lookup\n"
        self.assertEqual(parse_tags(text),dict(lookup=2000,background=600))
        self.assertEqual(parse_tags(""),dict(lookup=None,background=None))

    def test_quantile_and_zero_denominator(self):
        self.assertAlmostEqual(quantile([0,10,20,30],.99),29.7)
        self.assertIsNone(quantile([],.99));self.assertIsNone(ratio(0,0))

    def test_missing_or_reset_counter_is_unknown(self):
        self.assertIsNone(counter_delta(None,{}))
        self.assertIsNone(counter_delta({},dict(lookup=1)))
        self.assertIsNone(counter_delta(dict(lookup=3),dict(lookup=1)))
        self.assertEqual(counter_delta(dict(lookup=dict(search=2)),dict(lookup=dict(search=5))),dict(lookup=dict(search=3)))

    def test_missing_cpu_process_not_zero(self):
        samples=[dict(monotonic_ns=t,processes=[dict(pid=1,role="gateway",cpu_seconds=t/1e9,rss_bytes=100)]) for t in (0,100,200,300)]
        result=cpu_bounds(samples,50,250,2)
        self.assertIsNone(result["service_ms_per_success_lower"])
        self.assertIsNone(result["upper_seconds"]["embedding"])
        self.assertEqual(result["boundary_overshoot_ms"],.0001)


if __name__=="__main__":unittest.main()
