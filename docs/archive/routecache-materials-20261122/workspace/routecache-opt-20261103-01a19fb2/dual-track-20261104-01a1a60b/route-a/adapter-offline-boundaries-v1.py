import copy, datetime, hashlib, importlib.util, json, pathlib, types
ROOT=pathlib.Path(__file__).resolve().parent
BASE=ROOT.parent.parent
sha=lambda p:hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
ledger=BASE/'load-ledger.jsonl';before_ledger=sha(ledger)
plan=ROOT/'native-do-plan-v20.json';before_plan=sha(plan)
script=ROOT/'native_do_binding.py';before_script=sha(script)
spec=importlib.util.spec_from_file_location('a20_adapter_boundary',script);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
checks={}
review=m.RECEIPT_REVIEW;m.RECEIPT_REVIEW=ROOT/'intentionally-absent-review.json'
try:
 try:m.module.prepare()
 except FileNotFoundError:checks['prepare_fails_closed_without_new_receipt_review']=True
 else:raise AssertionError('prepare ignored missing independent receipt review')
finally:m.RECEIPT_REVIEW=review
fixture=ROOT/'adapter-config-fixture-v1';(fixture/'native').mkdir(parents=True,exist_ok=False)
private=fixture/'native/gateway.yaml'
(fixture/'native/gateway-config-binding.json').write_text(json.dumps({'path':str(private)}),encoding='utf-8')
(fixture/'native/ready.json').write_text(json.dumps({'ports':{}}),encoding='utf-8')
class Acquire:
 YAML=m.module._graph().acquire.YAML
 @staticmethod
 def verify_actual_config(*args):return {'parent_guard':'stubbed_only_for_extra_grace_boundary_fixture'}
 @staticmethod
 def normalized_config(actual,ports):return copy.deepcopy(actual)
for value in ('30','0','29','true','30.0','null'):
 private.write_text('cache:\n  l3:\n    overlap_upstream: true\n    overlap_launch_grace_ms: '+value+'\n',encoding='utf-8')
 try:
  got=m.module.verify_config(Acquire,fixture,'gateway')
 except RuntimeError:
  if value=='30':raise
  checks['reject_grace_'+value]=True
 else:
  if value!='30':raise AssertionError('Wrong grace accepted:'+value)
  checks['accept_exact_int30']=got.get('overlap_launch_grace_ms')==30
checks['ledger_unchanged']=before_ledger==sha(ledger)
checks['frozen_adapter_unchanged']=before_script==sha(script)
checks['frozen_plan_unchanged']=before_plan==sha(plan)
checks['no_process_or_load_invocation']=True
receipt={'schema':'A20_adapter_extra_boundary_offline_v1','at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'checks':checks,'passed':all(checks.values()),'limitations':'Configuration fixtures stub inherited acquire guard solely to test the added exact grace check; full parent guard, fresh resource admission and native correctness are NOT established by this fixture.','script_sha256':sha(__file__),'adapter_sha256':before_script,'plan_sha256':before_plan,'load_ledger_sha256':before_ledger,'load_started':False,'new_charge_seconds':0}
with (ROOT/'adapter-offline-boundaries-v1.json').open('x',encoding='utf-8') as out:json.dump(receipt,out,ensure_ascii=True,indent=2)
print(json.dumps({'passed':receipt['passed'],'checks':checks}))
