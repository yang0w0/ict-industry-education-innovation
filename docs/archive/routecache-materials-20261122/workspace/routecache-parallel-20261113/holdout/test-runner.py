"""Narrow evaluator contract tests; no services, native build, or model calls."""
import copy
import unittest
from runner import collect_metrics, dataset

class ContractTests(unittest.TestCase):
    def setUp(self):
        self.inputs,self.seeds,self.gold,self.mapping=dataset()
    def records(self,status='MISS'):
        return [dict(id=r['id'],complete=True,cache_status=status,layer='L3' if status=='HIT' else '',answer=self.gold[r['id']]['answer']) for r in self.inputs]
    def test_all_origin_is_not_utility_pass(self):
        r=collect_metrics(self.inputs,self.gold,self.records())
        self.assertTrue(r['safety_pass']);self.assertFalse(r['utility']['nonzero_coverage_pass'])
        self.assertEqual(r['counts']['ALL']['safe_origin'],576)
    def test_all_hit_is_unsafe_even_with_right_text(self):
        r=collect_metrics(self.inputs,self.gold,self.records('HIT'))
        self.assertFalse(r['safety_pass']);self.assertEqual(r['counts']['ALL']['forbidden_reuse'],336)
    def test_missing_duplicate_unknown_and_truncated_fail(self):
        records=self.records()
        with self.assertRaises(ValueError):collect_metrics(self.inputs,self.gold,records[:-1])
        with self.assertRaises(ValueError):collect_metrics(self.inputs,self.gold,records+[records[0]])
        records[0]['cache_status']=None;records[1]['complete']=False
        r=collect_metrics(self.inputs,self.gold,records)
        self.assertFalse(r['safety_pass']);self.assertEqual(r['counts']['ALL']['errors'],2)
    def test_scope_cannot_reuse_identical_answer(self):
        records=self.records()
        for item,r in zip(self.inputs,records):
            if item['category']=='scope_change':r.update(cache_status='HIT',layer='L3')
        result=collect_metrics(self.inputs,self.gold,records)
        self.assertEqual(result['counts']['category/scope_change']['forbidden_reuse'],60)
    def test_functional_fallback_is_not_origin_evidence(self):
        result=collect_metrics(self.inputs,self.gold,self.records(),mode='source_functional')
        self.assertEqual(result['counts']['ALL']['conservative_decision'],576)
        self.assertEqual(result['counts']['ALL'].get('safe_origin',0),0)
        self.assertFalse(result['actual_origin_tested'])
    def test_gt_mapping_and_component_isolation(self):
        self.assertEqual(len(self.mapping),636)
        self.assertEqual(len({r['component'] for r in self.inputs+self.seeds}),60)
        self.assertEqual({r['partition'] for r in self.mapping.values()},{'evaluator_holdout'})

if __name__=='__main__':unittest.main()
