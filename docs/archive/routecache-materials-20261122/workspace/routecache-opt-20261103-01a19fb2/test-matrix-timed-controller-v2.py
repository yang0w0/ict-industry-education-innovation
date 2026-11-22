"""Tiny offline controller ownership/CLI/control-flow fixtures; no process or HTTP."""
from pathlib import Path
import copy,hashlib,json,os,shutil,tempfile,types,unittest
from contextlib import nullcontext
from unittest.mock import patch
import matrix_timed_controller_v2 as c
import native_stack
import acquire_timeout_diagnostic_runner_v4 as old
from archive_replace import reject_reparse

class ControllerV2(unittest.TestCase):
 def setUp(self):
  self.parent=c.BASE/'matrix-controller-v2-fixtures';self.parent.mkdir(exist_ok=True);reject_reparse(self.parent)
  self.root=Path(tempfile.mkdtemp(prefix='offline-',dir=self.parent)).resolve()
 def tearDown(self):
  root=self.root.resolve(strict=True);parent=self.parent.resolve(strict=True)
  if root==parent or parent not in root.parents or not parent.is_relative_to(c.BASE.resolve()):raise RuntimeError('Cleanup escaped owned BASE fixture')
  reject_reparse(root);shutil.rmtree(root)
 def test_all_six_native_C60_caps_workers_processors_and_old_duration_refused(self):
  (self.root/'input').write_text('{}\n')
  for n in c.LEVELS:
   spec=c.tier(n);argv=c.timed_command({'endpoint':'http://127.0.0.1:1/v1/chat/completions','api_key':'offline'},self.root,self.root/'input',spec['cap'],n,spec['workers'])
   result=c.validate_cli(argv,n)
   self.assertEqual((result['phase']['requests'],result['phase']['concurrency'],result['phase']['duration'],result['phase']['grace_period']),(spec['cap'],n,60,120));self.assertEqual(result['workers'],min(n,16));self.assertEqual(result['record_processors'],4)
   self.assertIn('--export-http-trace',argv);self.assertIn('--use-server-token-count',argv);self.assertIn('--no-fixed-schedule',argv)
  argv[argv.index('--benchmark-duration')+1]='600'
  with self.assertRaises(RuntimeError):c.validate_cli(argv,64)
 def test_parameter_types_roles_and_short_scope(self):
  self.assertEqual([c.tier(n)['cap'] for n in c.LEVELS],[600,2400,4800,6000,6000,6000]);self.assertEqual(c.roles(1),('gateway',));self.assertEqual(c.roles(4),('direct','gateway'))
  for value in (True,0,2,65):
   with self.assertRaises(ValueError):c.tier(value)
  with self.assertRaises(ValueError):c.paths(self.root,4)
  for n in c.LEVELS:
   root,data,protocol=c.paths(c.ROOT,n);self.assertEqual(data.name,f'c{n:03d}');self.assertEqual(protocol.name,f'protocol-{c.tag(n)}.json')
 def test_runner_never_writes_old_checkpoint_history_or_wrong_triple(self):
  for n in c.LEVELS:
   source=c.runner_source(n);compile(source,'owned-adaptation','exec');spec=c.tier(n)
   self.assertNotIn("root / 'checkpoint.json'",source);self.assertNotIn("root / 'aggregate-live-inventory-history.jsonl'",source)
   self.assertIn(f"root / 'checkpoint-{c.tag(n)}.json'",source);self.assertIn(f"root / 'c{n:03d}' / 'aggregate-live-inventory-history-v2.jsonl'",source)
   self.assertIn(f"count, concurrency, workers = ({spec['cap']}, {n}, {spec['workers']})",source);self.assertIn("'capacity': 1024",source);self.assertIn('elapsed > 240',source)
 def test_runner_graph_environment_does_not_mutate_old_namespaces(self):
  before=copy.deepcopy(native_stack.ASSETS);oldroot=old.ROOT;oldaction=old._action_root;oldenv=old.environment
  g=c.graph();r=c.local_runner(self.root,4);out=self.root/'out';out.mkdir();env=r.environment(out)
  self.assertEqual(native_stack.ASSETS,before);self.assertEqual(old.ROOT,oldroot);self.assertEqual(old._action_root,oldaction);self.assertIs(old.environment,oldenv)
  self.assertIsNot(r.run_arm,old.run_arm);self.assertIsNot(g.native.NativeStack,native_stack.NativeStack);self.assertEqual(env['ROUTECACHE_NATIVE_END_OBSERVER_V1'],'1')
 def test_short_stack_state_has_outer_batch_ownership_without_HTTP(self):
  g=c.graph();state=self.root/'c004';state.mkdir()
  with patch.object(g.native.NativeStack,'_verify_assets',lambda instance:instance._write(instance.base/'asset-verification.json',{'synthetic_fixture':True})):stack=g.Stack(state,capacity=1024,base_name='nc',owner_root=self.root)
  self.assertEqual(stack.base,state/'nc');self.assertEqual(stack.root,self.root);self.assertEqual(stack._inside(self.root/'batches/c004-direct'),self.root/'batches/c004-direct')
  with self.assertRaises(ValueError):stack._inside(self.parent/'foreign')
  self.assertEqual(stack.processes,[])
 def test_actual_C1_data_remains_original_master_prefix(self):
  actual=c.data_binding(c.ROOT/'data/c001',1);self.assertEqual(actual['requests'],600);self.assertEqual(actual['files']['requests.jsonl'],'8f6d4f5034e250327bc4689d02511c3ac3bc9f163945a5847c3623ca6dd83241')
 def test_recovery_binding_requires_independent_receipt_and_current_original_bytes(self):
  needed=['protocol-c001.json','checkpoint.json','dispatch-c001.json']+['batches/c001-direct/'+x for x in ('window.json','launch.json','native/closed.json','resources.jsonl','artifacts/profile_export_aiperf.json','artifacts/profile_export_raw.jsonl.gz','artifacts/profile_export.jsonl.gz')]
  for name in needed:
   path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps({'state':'incomplete'}))
  true_sha=c.sha
  def bound_sha(path):
   if Path(path).name=='matrix_c1_direct_recovery_v1.py':return 'a'*64
   if Path(path).name=='matrix_timed_verify_v2.py':return 'b'*64
   return true_sha(path)
  value={'passed':True,'scope':'offline_recovery_of_existing_C1_direct_only','immutable_original_sha256':{str(self.root/name):true_sha(self.root/name) for name in needed}}
  for key,name in [('original_protocol_sha256','protocol-c001.json'),('original_checkpoint_sha256','checkpoint.json'),('original_dispatch_sha256','dispatch-c001.json')]:value[key]=true_sha(self.root/name)
  receipt=self.root/'c001-direct-offline-recovery-v1.json';receipt.write_text(json.dumps(value));review=self.root/'c001-direct-offline-recovery-v1-independent-review.json'
  review.write_text(json.dumps({'accepted':True,'receipt_sha256':true_sha(receipt),'recovery_source_sha256':'a'*64,'verifier_v2_sha256':'b'*64}))
  plan={'c001_direct_recovery':{'receipt_path':str(receipt),'receipt_sha256':true_sha(receipt),'review_path':str(review),'review_sha256':true_sha(review)}}
  with patch.object(c,'sha',side_effect=bound_sha):
   self.assertEqual(c.recovery_binding(self.root,plan)['receipt_sha256'],true_sha(receipt))
   original=self.root/'batches/c001-direct/window.json';original.write_text('changed')
   with self.assertRaisesRegex(RuntimeError,'immutable evidence'):c.recovery_binding(self.root,plan)
 def run_fake(self,n,*,integrity=True):
  events=[];started=[];closed=[];totals=[33012]
  class Stack:
   def __init__(self,root,capacity,base_name,*,owner_root):self.base=root/base_name;self.capacity=capacity;self.owner=owner_root
   def start_dependencies(self):started.append((self.base,self.capacity))
  def event(**row):
   events.append(row)
   if row['event']=='LOAD_CHARGED_BEFORE_ACTIVATION':totals[0]+=row['charged_seconds']
  bench=types.SimpleNamespace(dispatch_guard=lambda scope:nullcontext(),charged=lambda:totals[0],event=event,live_arm_admission=lambda *a:None,final_resources=lambda *a:None)
  acquire=types.SimpleNamespace(close_role_stack=lambda stack,role:closed.append(role),final_role_resources=lambda *a:None,verify_actual_config=lambda *a:{})
  graph=types.SimpleNamespace(bench=bench,acquire=acquire,Stack=Stack)
  def run(stack,root,role,*args,**kwargs):(root/'batches'/f'c{n:03d}-{role}').mkdir(parents=True)
  protocol=self.root/f'protocol-{c.tag(n)}.json';protocol.write_text('{}')
  contexts=[patch.object(c,'paths',return_value=(self.root,self.root,protocol)),patch.object(c,'graph',return_value=graph),patch.object(c,'preflight',return_value={}),patch.object(c,'verify_frozen',return_value=({},graph)),patch.object(c,'local_runner',return_value=types.SimpleNamespace(run_arm=run)),patch.object(c,'seal'),patch('matrix_timed_verify_v2.verify',return_value={'passed':integrity,'expected_UUID_start':{'u':1},'issued_count':1,'performance_passed':False}),patch.object(c.parent_gate,'native_parent_closure',return_value={}),patch.object(c.parent_gate,'bind_parent_closure_to_gate',return_value=None),patch('record_end_observation_gate_v2.verify',return_value={'passed':True}),patch.object(c,'processor_links',return_value={'passed':True})]
  from contextlib import ExitStack
  with ExitStack() as patches:
   for item in contexts:patches.enter_context(item)
   if integrity:state=c.execute(n,self.root)
   else:
    with self.assertRaisesRegex(RuntimeError,'whole-population'):c.execute(n,self.root)
    state=json.loads((self.root/f'checkpoint-{c.tag(n)}.json').read_text())
  return state,events,started,closed,totals[0]
 def test_C1_resume_activates_only_O_preserves_old_failure_and_precharges250(self):
  original=self.root/'checkpoint.json';original.write_bytes(b'original failed C1');dispatch=self.root/'dispatch-c001.json';dispatch.write_bytes(b'original consumed D')
  state,events,started,closed,total=self.run_fake(1)
  self.assertEqual(closed,['gateway']);self.assertEqual(total,33262);self.assertEqual(state['completed_windows'],2);self.assertEqual(state['new_activated_windows'],1)
  self.assertEqual(original.read_bytes(),b'original failed C1');self.assertEqual(dispatch.read_bytes(),b'original consumed D');self.assertFalse((self.root/'batches/c001-direct').exists());self.assertEqual(started[0][0],self.root/'c001/nt')
 def test_later_tier_D_O_serial_despite_performance_failure_precharges500(self):
  state,events,started,closed,total=self.run_fake(4)
  self.assertEqual(closed,['direct','gateway']);self.assertEqual(total,33512);self.assertEqual(state['state'],'complete');self.assertEqual(state['completed_windows'],2);self.assertEqual(state['new_activated_windows'],2)
  self.assertEqual([p for p,capacity in started],[self.root/'c004/nc',self.root/'c004/nt']);self.assertTrue(all(capacity==1024 for p,capacity in started))
 def test_integrity_failed_D_stops_O_keeps_one_charge_and_new_checkpoint(self):
  state,events,started,closed,total=self.run_fake(8,integrity=False)
  self.assertEqual(closed,['direct']);self.assertEqual(total,33262);self.assertEqual(state['state'],'incomplete');self.assertEqual(state['completed_windows'],0);self.assertEqual(state['new_activated_windows'],1);self.assertFalse((self.root/'batches/c008-gateway').exists())
 def test_repeat_dispatch_or_existing_state_refused_before_preflight(self):
  (self.root/'dispatch-c004.json').write_text('{}')
  with patch.object(c,'paths',return_value=(self.root,self.root,self.root/'protocol-c004.json')):
   with self.assertRaisesRegex(RuntimeError,'never repeated'):c.execute(4,self.root)
 def test_exclusive_write_never_overwrites(self):
  p=self.root/'receipt.json';c.write_new(p,{'x':1});old=p.read_bytes()
  with self.assertRaises(FileExistsError):c.write_new(p,{'x':2})
  self.assertEqual(p.read_bytes(),old)

if __name__=='__main__':unittest.main(verbosity=2)
