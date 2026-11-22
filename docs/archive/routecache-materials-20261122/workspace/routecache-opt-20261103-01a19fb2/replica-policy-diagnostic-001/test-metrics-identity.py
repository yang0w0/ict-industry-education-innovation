"""Four pure fixtures using the unchanged generic parser; no HTTP or native dispatch."""
from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from acquire_timeout_diagnostic_runner_v4 import parse_mock_metrics
from metrics_identity import METRICS,validate_node_metrics

def body(node='mock-a',model='mock'):
 return ('vllm:num_requests_running{model_name="'+model+'",node="'+node+'"} 0\n'
         +'mock:requests_completed_total{node="'+node+'"} 12\n'
         +'mock:requests_failed_total{node="'+node+'"} 0\n'
         +'mock:requests_rejected_total{node="'+node+'"} 0\n').encode()

def parsed(raw,status=200):return {**parse_mock_metrics(raw),'mock_poll_http_status':status,'mock_poll_begin_unix_ns':123}

class Identity(unittest.TestCase):
 def invalid(self,p,**identity):
  before=copy.deepcopy(p);result=validate_node_metrics(p,node=identity.get('node','mock-a'),model=identity.get('model','mock'))
  self.assertFalse(result['mock_node_identity_valid']);self.assertTrue(result['mock_node_identity_errors'])
  self.assertTrue(all(result[k] is None for k in METRICS));self.assertEqual(p,before)
  self.assertEqual(result['mock_metric_series'],before['mock_metric_series'])
  self.assertNotIn('mock_poll_end_unix_ns',result)
 def test_real_generic_parser_accepts_each_exact_node_including_zero(self):
  for node in ('mock-a','mock-b','mock-c'):
   with self.subTest(node=node):
    p=parsed(body(node));before=copy.deepcopy(p);result=validate_node_metrics(p,node=node,model='mock')
    self.assertTrue(result['mock_node_identity_valid']);self.assertEqual(result['mock_node_identity_errors'],[])
    self.assertEqual([result[k] for k in METRICS],[0,12,0,0]);self.assertEqual(p,before)
    self.assertEqual(result['mock_metric_series'],p['mock_metric_series'])
 def test_wrong_node_or_model_or_extra_label_rejects_all_numbers(self):
  for raw in (body('mock-b'),body(model='wrong-model'),body().replace(b'node="mock-a"} 12',b'node="mock-a",extra="x"} 12')):
   with self.subTest(raw=raw):self.invalid(parsed(raw))
 def test_duplicate_series_missing_series_or_duplicate_label_rejected(self):
  raw=body();duplicate=raw+b'mock:requests_completed_total{node="mock-a"} 2\n'
  missing=b'\n'.join(raw.splitlines()[:-1])+b'\n'
  labels=raw.replace(b'node="mock-a"} 12',b'node="mock-a",node="mock-a"} 12')
  for value in (duplicate,missing,labels):
   with self.subTest(raw=value):self.invalid(parsed(value))
 def test_nan_negative_http_status_and_scalar_mismatch_do_not_become_zero(self):
  for p in (parsed(body().replace(b'} 12',b'} NaN')),parsed(body().replace(b'} 12',b'} -1')),parsed(body(),503),parsed(body(),'200')):
   with self.subTest(parsed=p):self.invalid(p)
  p=parsed(body());p['mock_completed_total']=13;self.invalid(p)

if __name__=='__main__':unittest.main(verbosity=2)
