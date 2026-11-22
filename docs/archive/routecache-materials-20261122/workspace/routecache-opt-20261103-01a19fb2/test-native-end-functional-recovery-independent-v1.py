"""Independent narrow-function recovery scope tests; no native load or originals edit."""
import copy
import importlib
import json
from pathlib import Path
import unittest

BASE=Path(__file__).resolve().parent
PILOT=BASE/'native-end-pilot-001'

class FunctionalRecoveryScope(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.helper=importlib.import_module('offline_verify_native_end_functional_pilot_v1')
 def setUp(self):
  self.protocol=json.loads((PILOT/'protocol.json').read_text(encoding='utf-8'))
  self.strict=json.loads((PILOT/'batches/acquire-control-2ms/independent-verification.json').read_text(encoding='utf-8'))
  self.window=json.loads((PILOT/'batches/acquire-control-2ms/window.json').read_text(encoding='utf-8'))
  self.checkpoint=json.loads((PILOT/'checkpoint.json').read_text(encoding='utf-8'))
 def call(self):return self.helper.validate_exception(self.protocol,self.strict,self.window,self.checkpoint)
 def test_exact_original_predeclared_functional_exception(self):
  result=self.call();self.assertIsInstance(result,dict)
 def test_score_formal_other_scope_and_fullcount_are_forbidden(self):
  for field,value in [('scope','nonscore_acquire_timeout_diagnostic'),('scope','routecache_full_screen'),('score_eligible',True),('formal_acceptance',True),('requests_per_arm',65536),('concurrency',64)]:
   with self.subTest(field=field,value=value):
    original=self.protocol[field];self.protocol[field]=value
    try:
     with self.assertRaises(ValueError):self.call()
    finally:self.protocol[field]=original
 def test_more_than_one_issue_or_wrong_example_cannot_be_dropped(self):
  key='successful_http_peak_differs_from_configured_concurrency'
  original=copy.deepcopy(self.strict)
  variants=[{'integrity_issues':{key:1,'request_errors_present':1}}, {'integrity_issues':{key:2}},
            {'integrity_issues':{}}, {'issue_examples':{key:[63]}}, {'issue_examples':{key:[64,64]}}, {'passed':True}]
  for update in variants:
   with self.subTest(update=update):
    self.strict=copy.deepcopy(original);self.strict.update(update)
    with self.assertRaises(ValueError):self.call()
  self.strict=original
 def test_actual_peak_must_be_exact64_not_configured_or_arbitrary(self):
  key='http_observed_concurrency_successful_complete'
  for bad in (0,63,65,1024):
   with self.subTest(peak=bad):
    original=self.strict[key]['peak'];self.strict[key]['peak']=bad
    try:
     with self.assertRaises(ValueError):self.call()
    finally:self.strict[key]['peak']=original
 def test_wrong_success_population_and_cohorts_reject(self):
  for bad in (63,65):
   with self.subTest(successful=bad):
    original=self.strict['counts']['successful_complete'];self.strict['counts']['successful_complete']=bad
    try:
     with self.assertRaises(ValueError):self.call()
    finally:self.strict['counts']['successful_complete']=original
  self.strict['cohort_counts']={'NEW':33,'REPEAT':31}
  with self.assertRaises(ValueError):self.call()
 def test_wrong_window_or_any_original_failure_reject(self):
  for field,value in [('planned_requests',65536),('concurrency',64),('state','failed'),('exit_code',1),('failure','other-error'),('snapshot_failure','missing-snapshot')]:
   with self.subTest(field=field,value=value):
    existed=field in self.window;original=self.window.get(field);self.window[field]=value
    try:
     with self.assertRaises(ValueError):self.call()
    finally:
     if existed:self.window[field]=original
     else:del self.window[field]
 def test_old_failed_checkpoint_must_not_be_promoted(self):
  for field,value in [('state','complete'),('completed_windows',1),('expected_windows',2),('score_eligible',True)]:
   with self.subTest(field=field,value=value):
    original=self.checkpoint[field];self.checkpoint[field]=value
    try:
     with self.assertRaises(ValueError):self.call()
    finally:self.checkpoint[field]=original

if __name__=='__main__':unittest.main(verbosity=2)
