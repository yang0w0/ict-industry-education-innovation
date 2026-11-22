"""Synthetic only: no historical or newly measured performance inputs."""
from copy import deepcopy
import unittest
from adjudicate import evaluate,read,RULES

RULE=read(RULES)
def sample():return {'synthetic':True,'arms':{a:{'integrity_passed':True,'metrics':{m:'100' for m in RULE['metrics']}} for a in RULE['execution_order']}}
def setb(data,metric,b1,b2=None):
 data['arms']['B1']['metrics'][metric]=str(b1);data['arms']['B2']['metrics'][metric]=str(b1 if b2 is None else b2)
def verdict(d):return evaluate(d)['decision']

class AdjudicationBoundaries(unittest.TestCase):
 def test_no_gain(self):self.assertEqual(verdict(sample()),'NO_DEMONSTRATED_GAIN')
 def test_three_primary_exact_gain_boundaries(self):
  for metric,value in [('ttft_p99_ms','97'),('tpot_mean_ms','97'),('success_rps','103')]:
   with self.subTest(metric=metric):
    d=sample();setb(d,metric,value);self.assertEqual(verdict(d),'CONDITIONAL_KEEP')
 def test_exact_two_percent_boundaries_all_pass(self):
  d=sample()
  for metric,spec in RULE['metrics'].items():setb(d,metric,'98' if spec['direction']=='higher' else '102')
  result=evaluate(d);self.assertEqual(result['decision'],'NO_DEMONSTRATED_GAIN');self.assertTrue(all(not p['failed_protections'] for p in result['pairs']))
 def test_micro_worsening_in_other_primaries_allowed(self):
  d=sample();setb(d,'ttft_p99_ms','97');setb(d,'tpot_mean_ms','101','99');setb(d,'success_rps','99','101')
  self.assertEqual(verdict(d),'CONDITIONAL_KEEP')
 def test_same_protection_failure_rejects_for_every_metric(self):
  for metric,spec in RULE['metrics'].items():
   with self.subTest(metric=metric):
    d=sample();setb(d,metric,'97.999999999999999999999' if spec['direction']=='higher' else '102.000000000000000000001')
    self.assertEqual(verdict(d),'REJECT')
 def test_single_pair_failure_is_inconclusive(self):
  d=sample();setb(d,'ttft_p99_ms','97');setb(d,'tpot_p50_ms','102.00001','100');self.assertEqual(verdict(d),'INCONCLUSIVE')
 def test_different_protection_failures_is_inconclusive(self):
  d=sample();setb(d,'ttft_p99_ms','103','100');setb(d,'tpot_mean_ms','100','103');self.assertEqual(verdict(d),'INCONCLUSIVE')
 def test_different_primary_gain_each_pair_is_no_demonstrated_gain(self):
  d=sample();setb(d,'ttft_p99_ms','97','100');setb(d,'tpot_mean_ms','100','97');self.assertEqual(verdict(d),'NO_DEMONSTRATED_GAIN')
 def test_slightly_missed_three_percent_is_not_gain(self):
  d=sample();setb(d,'ttft_p99_ms','97','97.000000000000000000001');self.assertEqual(verdict(d),'NO_DEMONSTRATED_GAIN')
 def test_integrity_missing_arm_nan_inf_zero_is_inconclusive(self):
  for value in (None,'NaN','Infinity','0','-1',True):
   with self.subTest(value=value):
    d=sample();setb(d,'ttft_p99_ms','97');d['arms']['A1']['metrics']['success_rps']=value;self.assertEqual(verdict(d),'INCONCLUSIVE')
  d=sample();del d['arms']['A2'];self.assertEqual(verdict(d),'INCONCLUSIVE')
  d=sample();d['arms']['A2']['integrity_passed']=False;self.assertEqual(verdict(d),'INCONCLUSIVE')

if __name__=='__main__':unittest.main(verbosity=2)
