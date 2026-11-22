"""Exporter data contracts only, no assertion of Go product behavior."""
import unittest
from export_trace import convert,summarize,SCOPES

class ExportContract(unittest.TestCase):
    def test_missing_or_old_trace_remains_unknown(self):
        for trace in ([],[{'stage':'entry'}]):
            row=convert('r','fact',trace)
            self.assertEqual(row['steps'],{})
            self.assertIn('UNKNOWN',row['trace_status'])

    def test_scope_snapshot_is_not_a_match_or_guard_pass(self):
        row=convert('r','fact',[{'stage':'query_scopes','diagnostic_version':2,
            'query_scope_values':{k:'a'*64 for k in SCOPES}}])
        self.assertTrue(row['actual_query_scopes_observed'])
        self.assertEqual(row['steps']['query_scopes']['outcome'],'UNKNOWN')
        self.assertEqual(row['whole_live_scope_eligible_set'],'UNKNOWN')

    def test_repeated_facts_do_not_inflate_fact_denominators(self):
        a=convert('one','same',[{'stage':'normal_admission','diagnostic_version':2,'accepted':False}])
        b=convert('two','same',[{'stage':'normal_admission','diagnostic_version':2,'accepted':True}])
        result=summarize([a,b])['normal_admission']
        self.assertEqual((result['requests'],result['distinct_facts']),(2,1))
        self.assertEqual((result['facts_with_pass'],result['facts_with_reject']),(1,1))

    def test_export_never_copies_undeclared_plaintext_from_trace(self):
        row=convert('r','fact',[{'stage':'entry','diagnostic_version':2,'model':'private-model-name','answer':126}])
        import json
        self.assertNotIn('private-model-name',json.dumps(row))
        self.assertIsInstance(row['steps']['entry']['events'][0]['answer'],str)

if __name__=='__main__':unittest.main()
