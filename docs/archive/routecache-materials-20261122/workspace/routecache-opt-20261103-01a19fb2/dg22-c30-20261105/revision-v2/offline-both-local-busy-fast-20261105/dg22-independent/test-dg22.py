import unittest
import audit_dg22 as a


class AuditTests(unittest.TestCase):
    def test_local_zero_is_valid(self):
        f={(n,name):{"valid":True,"source":"request_path_ewma","value":0} for n in ["mock-a","mock-b"] for name in a.POLICIES["ETL"]}
        self.assertTrue(a.bothlocal(f,a.POLICIES["ETL"]))
        f["mock-b","effective_tpot_ms"]["source"]="cluster_aggregate"
        self.assertFalse(a.bothlocal(f,a.POLICIES["ET"]))

    def test_missing_not_zero_filled(self):
        self.assertIsNone(a.bothlocal({},a.POLICIES["ET"]))
        self.assertEqual(a.stats([]),{"n":0,"mean":None,"min":None,"max":None})

    def test_busy_fast_requires_idle_slow(self):
        self.assertTrue(a.busy_fast(1,0))
        self.assertFalse(a.busy_fast(17,12))
        self.assertFalse(a.busy_fast(0,0))

    def test_original_denominators_and_all_sensitivities(self):
        j=a.load(a.HERE/"DG22-INDEPENDENT.json")
        for arm,n,e in zip(j["arms"],[1541,1562],[1511,1532]):
            self.assertEqual(arm["native_n"],n)
            self.assertEqual(arm["original_native_tail_n"],16)
            for p in a.POLICIES:
                self.assertEqual(arm["policies"][p]["evaluable_denominator"],e)
                self.assertEqual(arm["policies"][p]["common_event_n"],0)
                self.assertEqual(arm["policies"][p]["event_actual_backend_queue_ms"]["n"],0)

    def test_only_one_non_event_representative_and_unknown_alternative(self):
        j=a.load(a.HERE/"DG22-INDEPENDENT.json");r=j["representative"]
        self.assertEqual(r["S1_original"],"mock-b")
        self.assertEqual(r["final"],"mock-a")
        self.assertFalse(r["is_common_event"])
        self.assertEqual(r["unselected_node_same_request_outcome"],"UNKNOWN")

    def test_consumed_evidence_and_ledger_preserved(self):
        j=a.load(a.HERE/"DG22-INDEPENDENT.json")
        for name,digest in j["preservation"]["sources_relative_to_experiment_root"].items():self.assertEqual(a.sha(a.BASE/name),digest)
        self.assertEqual(j["preservation"]["script_sha256"],a.sha(a.HERE/"audit_dg22.py"))
        self.assertEqual([f["count"] for f in j["preservation"]["frozen_bindings"]],[21,251,19])


if __name__=="__main__":unittest.main(verbosity=2)
