import csv
import unittest
import screen_exact as a


def observations(fail=False):
    fit=[{"request_id":f"f{i}","selected_ns":0,"observed_ns":i+1,"T":1,"D":1} for i in range(8)]
    inflight=[{"request_id":"inflight","selected_ns":7,"observed_ns":9,"T":9,"D":9}]
    cal=[{"request_id":f"c{i}","selected_ns":9,"observed_ns":10+i,"T":1,"D":1} for i in range(8)]
    hold=[{"request_id":f"h{i}","selected_ns":18,"observed_ns":20+i,"T":100 if fail and i==0 else 1,"D":1} for i in range(8)]
    return fit+inflight+cal+hold


class ExactTests(unittest.TestCase):
    def test_inflight_cannot_enter_next_phase(self):
        m=a.one_model(observations())
        self.assertEqual([m[k] for k in ["fit_ready_ns","cal_ready_ns","holdout_ready_ns"]],[8,17,27])
        self.assertNotIn("inflight",[r["request_id"] for r in m["stages"]["calibration"]])
        self.assertTrue(m["passed"])

    def test_failed_first_holdout_cannot_retry(self):
        rows=observations(True)+[{"request_id":f"later{i}","selected_ns":30+i,"observed_ns":100+i,"T":1,"D":1} for i in range(50)]
        m=a.one_model(rows)
        self.assertFalse(m["passed"])
        self.assertEqual(m["holdout_hits"]["T"],7)
        self.assertEqual(m["holdout_ready_ns"],27)

    def test_readiness_strict_and_maximum_age(self):
        m=a.one_model(observations())
        self.assertFalse(a.usable(m,27))
        self.assertTrue(a.usable(m,28))
        self.assertTrue(a.usable(m,m["oldest_used_observed_ns"]+60*10**9))
        self.assertFalse(a.usable(m,m["oldest_used_observed_ns"]+60*10**9+1))

    def test_N8_P95_and_zero_K(self):
        self.assertEqual(a.p95(list(range(8))),7)
        self.assertIsNone(a.saving_requirement(739,0))
        self.assertEqual(a.saving_requirement(739,1),739)

    def test_real_counts_and_no_backfilled_predictions(self):
        j=a.load(a.HERE/"INDEPENDENT.json")
        self.assertEqual(j["decision"],"STOP_SINGLE_SCREEN_NO_IMPLEMENTATION_NO_LOAD")
        self.assertEqual([r["native_n"] for r in j["arms"]],[1541,1562])
        self.assertEqual([r["passed_cells"] for r in j["arms"]],[2,1])
        self.assertTrue(all(r["strict_marker_K"]==r["potential_supported_nonredirected_K"]==0 for r in j["arms"]))
        with open(a.HERE/"decisions.csv",encoding="utf-8",newline="") as f:rows=list(csv.DictReader(f))
        self.assertEqual(len(rows),3103)
        unavailable=[r for r in rows if r["potential_supported_nonredirected"]!="True"]
        self.assertTrue(all(r["origin_T"]==r["origin_D"]==r["alternate_T"]==r["alternate_D"]==r["decode_saving_lower"]==r["first_body_loss_upper"]=="" for r in unavailable))
        self.assertEqual(sum(r["original_319_322_subset"]=="True" for r in rows),641)

    def test_source_runner_and_ledger_preserved(self):
        j=a.load(a.HERE/"INDEPENDENT.json")
        for p,h in j["preservation"]["sources_relative_to_experiment_root"].items():self.assertEqual(a.sha(a.BASE/p),h)
        self.assertEqual(a.sha(a.HERE/"screen_exact.py"),j["preservation"]["script_sha256"])
        self.assertEqual([x["count"] for x in j["preservation"]["frozen_bindings"]],[21,251,19])


if __name__=="__main__":unittest.main(verbosity=2)
