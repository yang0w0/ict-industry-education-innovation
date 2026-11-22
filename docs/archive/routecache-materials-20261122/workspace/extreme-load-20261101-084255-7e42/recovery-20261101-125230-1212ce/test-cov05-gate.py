import datetime
import json
from pathlib import Path
import tempfile
import unittest
import cov05_gate as g

class GateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.gate = self.root/'gate.py'
        self.gate.write_text('gate', encoding='utf8')
        self.paths = {'gate': self.gate, 'window': self.root/'main/finite-windows'/f'{g.NAME}.json',
          'protocol': self.root/'protocol.json', 'bindings': self.root/'frozen-input-bindings.json',
          'policy': self.root/'main/finite-policy.json', 'manifest': self.root/'main/finite-execution-manifest.json',
          'workload': self.root/'main/finite-inputs/l1-cov-05/manifest.json',
          'growth': self.root/'main/growth-budget.json', 'growth_review': self.root/'c/growth-budget-review.json',
          'baseline_review': self.root/'batches/f1-l1-cov-05-r1-d/independent-review.json'}
        def put(key, obj):
            p=self.paths[key]; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(obj),encoding='utf8')
        put('protocol', {}); put('bindings', {}); put('policy', {'candidate_fingerprint':'x'}); put('manifest', {})
        trace=self.root/'trace'; trace.write_text('trace',encoding='utf8')
        put('workload', {'files': {'t': {'path':str(trace),'sha256':g.sha(trace)}},
             'planned_denominators':{'all_business':1508,'formal':1440,'formal_NEW':1440}})
        put('window', {'name':g.NAME,'execution_id':'l1-cov-05-r1-o','candidate_id':'candidate-1','arm':'O',
            'scenario':'miss','seconds':60,'seed':2026110101,'stage':'screen','order':['D','O'],'peak_rps':'24',
            'workload_manifest_sha256':g.sha(self.paths['workload'])})
        put('growth', {'protocol_sha256':g.sha(self.paths['protocol']), 'arms':{'O':{'fixed_bytes':1000,
             'per_request_bytes':1,'decoded_per_request_bytes':1}}})
        put('growth_review', {'approved':True,'budget_sha256':g.sha(self.paths['growth'])})
        put('baseline_review', {})
        ledger=self.root/'main/execution-ledger.jsonl'; ledger.write_text(json.dumps({'event':'CELL_CLOSED',
            'name':'f1-l1-cov-05-r1-d'})+'\n',encoding='utf8')
        self.decision=self.root/'decision.json'
        self.obj={'schema':'cov05_o_independent_admission_v1','approved':True,'expires_at':'2099-01-01T00:00:00+00:00',
          'candidate_fingerprint':'x','execution_id':'l1-cov-05-r1-o','scope':'24rps-60s-warm-short-steady-miss',
          'covers_all_resource_components':True,'prediction_pass':True,
          'predicted_batch_bytes':1000+1508+(20+112+64)*1048576,
          'sha256':{k:g.sha(p) for k,p in self.paths.items()}}
        self.save()
    def save(self): self.decision.write_text(json.dumps(self.obj),encoding='utf8')
    def tearDown(self): self.tmp.cleanup()
    def verify(self): return g.verify(self.root,self.decision,self.gate)
    def test_all_bound(self): self.assertTrue(self.verify()['approved'])
    def test_execution_is_disabled_even_if_checks_pass(self):
        with self.assertRaises(SystemExit): g.main()
    def test_missing_or_rejected_admission(self):
        self.obj['approved']=False; self.save()
        with self.assertRaises(ValueError): self.verify()
    def test_changed_growth_rejected(self):
        self.paths['growth'].write_text('{}',encoding='utf8')
        with self.assertRaises(ValueError): self.verify()
    def test_wrong_scope_rejected(self):
        self.obj['scope']='anything'; self.save()
        with self.assertRaises(ValueError): self.verify()
    def test_used_window_rejected(self):
        (self.root/'batches'/g.NAME).mkdir()
        with self.assertRaises(ValueError): self.verify()
    def test_expired_rejected(self):
        self.obj['expires_at']='2000-01-01T00:00:00+00:00'; self.save()
        with self.assertRaises(ValueError): self.verify()
    def test_workload_changed_rejected(self):
        (self.root/'trace').write_text('changed',encoding='utf8')
        with self.assertRaises(ValueError): self.verify()

if __name__ == '__main__': unittest.main()
