import copy,hashlib,json,pathlib,tempfile,unittest
from evaluate4030 import evaluate,main
def window(ttft,tpot,rps=40):
 return {'concurrency':64,'peak_observed_client_concurrency':64,'dispatch_span_seconds':59.9,'native_summary':{'is_complete':True},'counts':{'requests':100,'native_raw_records':100,'native_metric_records':100,'failed':0,'truncated':0,'oracle_wrong':0,'successful_requests_missing_usage':0,'oracle_unmeasured':0,'measurement_errors':{}},'metrics':{'ttft_ms':{'p99':ttft},'delivery_tpot_ms':{'mean':1}},'groups':{'generation':{'delivery_tpot_ms':{'mean':tpot,'p99':tpot+5}}},'success_rps_including_drain':rps}
class TargetTests(unittest.TestCase):
 def setUp(self):self.d=window(1000,50,30);self.g=window(590,34);self.q={'seed_count':64,'seed_correct':64,'new_reused':0,'oracle_wrong':0}
 def test_genuine_both_targets(self):self.assertTrue(evaluate(self.d,self.g,self.q)['target_met'])
 def test_cache_zero_cannot_mask_origin_tpot(self):
  self.g['groups']['generation']['delivery_tpot_ms']['mean']=49
  self.assertFalse(evaluate(self.d,self.g,self.q)['target_met'])
 def test_failure_and_incomplete_windows_rejected(self):
  for kind in ['failed','short','records','bad_seed','ttft','p99','rps']:
   d,g,q=copy.deepcopy((self.d,self.g,self.q))
   if kind=='failed':d['counts']['failed']=1
   elif kind=='short':g['dispatch_span_seconds']=50
   elif kind=='records':g['counts']['native_raw_records']=99
   elif kind=='bad_seed':q['seed_correct']=63
   elif kind=='ttft':g['metrics']['ttft_ms']['p99']=610
   elif kind=='p99':g['groups']['generation']['delivery_tpot_ms']['p99']=60
   else:g['success_rps_including_drain']=29
   self.assertFalse(evaluate(d,g,q)['target_met'],kind)
 def test_three_repeat_gate_checks_identity_and_active_policy(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp);(root/'inputs').mkdir();(root/'inputs/main.jsonl').write_bytes(b'fixture')
   (root/'build-receipt.json').write_text(json.dumps({'binary_sha256':'candidate','baseline_binary_sha256':'baseline'}))
   manifest={'input_sha256':hashlib.sha256(b'fixture').hexdigest(),'engine_identities':['fixed'],'gateway_sha256':'candidate','issue_seconds':60}
   for i in range(1,4):
    for role,a in [('D',self.d),('G',self.g)]:
     p=root/f'C64-r{i}-enforce-{role}';p.mkdir()
     (p/'analysis.json').write_text(json.dumps(a));(p/'manifest.json').write_text(json.dumps(manifest))
     if role=='G':
      (p/'reuse-quality.json').write_text(json.dumps(self.q));(p/'diagnostics').mkdir()
      for stage,n in [('before',0),('after',1)]:
       (p/f'diagnostics/{stage}-instances.json').write_text(json.dumps({'first_token_joint':{'mode':'enforce','evaluated':n,'supported':n,'alternatives':n,'preferred_changes':n}}))
   self.assertTrue(main(root)['target_met_three_repeats'])
   p=root/'C64-r3-enforce-G/manifest.json';bad=dict(manifest,gateway_sha256='wrong');p.write_text(json.dumps(bad))
   self.assertFalse(main(root)['target_met_three_repeats'])
   p.write_text(json.dumps(manifest))
   (root/'C64-r3-enforce-G/diagnostics/after-instances.json').write_text(json.dumps({'first_token_joint':{'mode':'enforce','supported':1,'preferred_changes':0}}))
   self.assertFalse(main(root)['target_met_three_repeats'])
if __name__=='__main__':unittest.main()
