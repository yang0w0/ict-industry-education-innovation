import csv
import unittest
import audit_opportunity as a


class OpportunityTests(unittest.TestCase):
    def test_same_cell_bands_use_projected_and_visible_lengths(self):
        self.assertEqual(a.band(128,[128,512]),0)
        self.assertEqual(a.band(129,[128,512]),1)
        self.assertEqual((12-1)//4,2)
        self.assertEqual((13-1)//4,3)

    def test_windows_reject_future_completions_and_boundaries(self):
        self.assertTrue(a.window(20*10**9,29*10**9,20,30))
        self.assertFalse(a.window(29*10**9,30*10**9,20,30))
        self.assertFalse(a.window(30*10**9,31*10**9,20,30))
        self.assertFalse(a.window(19*10**9,21*10**9,20,30))

    def test_nearest_rank_P95_is_not_interpolated(self):
        self.assertEqual(a.p95(list(range(1,21))),19)
        self.assertIsNone(a.p95([]))

    def test_joint_coverage_is_its_own_required_gate(self):
        rows=[{"T_ms":0,"D_ms_per_Mock_unit":0} for _ in range(18)]
        rows += [{"T_ms":2,"D_ms_per_Mock_unit":0},{"T_ms":0,"D_ms_per_Mock_unit":2}]
        c=a.coverage(rows,0,0,1,1)
        self.assertTrue(c["T_pass"] and c["D_pass"])
        self.assertFalse(c["joint_pass"])

    def test_actual_counts_and_blocking_decision(self):
        j=a.load(a.HERE/"INDEPENDENT.json")
        self.assertFalse(j["overall_offline_pass"])
        self.assertEqual(j["decision"],"NO_GO_STOP_NO_IMPLEMENTATION_NO_LOAD")
        for r,expected in zip(j["arms"],[(319,163,66,65,66,66,59,53,49,0),(322,164,64,70,62,72,70,72,70,164)]):
            i=r["sample_inventory"];h=r["holdout"]
            actual=(r["original_unsupported_cohort"],r["after40_cohort"],i["donor_fit"]["n"],i["donor_cal"]["n"],i["target_cal"]["n"],i["target_holdout"]["n"],h["T_hits"],h["D_hits"],h["joint_hits"],r["arm_local_admissible_count"])
            self.assertEqual(actual,expected)
            self.assertLess(r["original_donor_model_witness_relative_ns"],r["first_target_calibration_selected_relative_ns"])
        self.assertEqual(j["new_load_seconds"],0)
        with open(a.HERE/"opportunities.csv",encoding="utf-8",newline="") as f:rows=list(csv.DictReader(f))
        earlier=[r for r in rows if int(r["selected_relative_ns"])<40*10**9]
        self.assertTrue(earlier)
        self.assertTrue(all(r["T_upper_ms"]==r["D_saving_lower_ms_per_Mock_unit"]==r["target_support_and_holdout_pass"]=="" for r in earlier))
        unavailable=[r for r in rows if r["all_model_feedback_strictly_prior_and_younger_60s"]!="True"]
        self.assertTrue(all(r["T_upper_ms"]==r["D_saving_lower_ms_per_Mock_unit"]==r["target_support_and_holdout_pass"]=="" for r in unavailable))

    def test_evidence_protocol_and_ledger_preserved(self):
        j=a.load(a.HERE/"INDEPENDENT.json")
        self.assertEqual(j["protocol_sha256"],a.PROTOCOL_SHA)
        for p,h in j["preservation"]["sources_relative_to_experiment_root"].items():self.assertEqual(a.sha(a.BASE/p),h,p)
        self.assertEqual(j["preservation"]["script_sha256"],a.sha(a.HERE/"audit_opportunity.py"))
        with open(a.HERE/"samples.csv",encoding="utf-8",newline="") as f:rows=list(csv.DictReader(f))
        windows={"donor_fit_0_10":(0,10),"donor_cal_10_20":(10,20),"target_old_fit_0_10":(0,10),"target_old_cal_10_20":(10,20),"target_cal_20_30":(20,30),"target_holdout_30_40":(30,40)}
        self.assertTrue(all(a.window(int(r["selected_relative_ns"]),int(r["observed_relative_ns"]),*windows[r["sample_role"]]) for r in rows))


if __name__=="__main__":unittest.main(verbosity=2)
