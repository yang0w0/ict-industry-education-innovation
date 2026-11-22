"""Three narrow offline checks; no service, native workload or fixture trees."""
from pathlib import Path
import ast,inspect,unittest
from unittest.mock import patch
import matrix_timed_controller_v4 as old
import matrix_timed_controller_v5 as v5
import matrix_timed_verify_v5 as gate

class Worker8(unittest.TestCase):
 def test_real_native_CLI_and_worker16_rejected(self):
  c=v5.c;argv=c.timed_command({'endpoint':'http://127.0.0.1:1/v1/chat/completions','api_key':'offline'},v5.ROOT/'preview',old.ROOT/'data/c064/requests.jsonl',6000,64,8)
  parsed=c.validate_cli(argv,64)
  self.assertEqual((parsed['workers'],parsed['record_processors']),(8,4))
  self.assertEqual((parsed['phase']['requests'],parsed['phase']['concurrency'],parsed['phase']['duration'],parsed['phase']['grace_period']),(6000,64,60,120))
  bad=argv.copy();bad[bad.index('--workers-max')+1]='16'
  with self.assertRaisesRegex(RuntimeError,'CLI drift'):c.validate_cli(bad,64)
  for flag in ('--export-http-trace','--use-server-token-count','--no-fixed-schedule'):self.assertIn(flag,argv)
 def test_only_new_C64_namespace_and_unchanged_execution_gates(self):
  c=v5.c;self.assertEqual(c.LEVELS,(64,));self.assertEqual(c.roles(64),('direct','gateway'))
  self.assertNotEqual(c.ROOT,old.ROOT);self.assertEqual(c.ROOT,v5.ROOT)
  with self.assertRaises(ValueError):c.paths(old.ROOT,64)
  with self.assertRaises(ValueError):c.tier(32)
  with self.assertRaises(ValueError):c.timed_command({},v5.ROOT/'preview',Path('unused'),6000,64,16)
  self.assertFalse(v5.headroom_value(12*1024**3-1)['admitted']);self.assertTrue(v5.headroom_value(12*1024**3)['admitted'])
  def body(source,name):
   n=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name==name)
   for entry in ast.walk(n):
    if isinstance(entry,ast.ImportFrom) and entry.module=='matrix_timed_verify_v5':entry.module='matrix_timed_verify_v4'
   return ast.dump(n)
  prior=(v5.BASE/'matrix_timed_controller_v4.py').read_text(encoding='utf-8');adapted=v5.adapted_source()
  for name in ('graph','execute','preflight','processor_links','validate_cli'):self.assertEqual(body(prior,name),body(adapted,name))
  self.assertEqual(v5.runner_source(64).count('_NATIVE_START_HEADROOM(root, out / "native-start-headroom.json")'),1)
  self.assertIn("sample['available_memory_bytes'] < LIMITS['memory_floor_bytes'] + LIMITS['next_action_memory_reserve_bytes']",v5.runner_source(64))
  self.assertEqual(old.sha(Path(old.__file__)),v5.PARENT_SHA)
 def test_verifier_changes_only_worker_expectation_and_missing_native_fails(self):
  original=inspect.getsource(gate.prior.verify)
  self.assertEqual(gate.worker_source().replace("('--workers-max','8')","('--workers-max',str(min(concurrency,16)))"),original)
  compile(gate.worker_source(),'v5-worker-source-fixture','exec')
  with self.assertRaises(ValueError):gate.verify(v5.ROOT/'missing',old.ROOT/'data/c064/labels.jsonl',cap=6000,concurrency=32)
  with patch.object(gate._gate.phase_gate,'verify',return_value={'passed':False,'failures':['missing fixture native terminal']}):
   result=gate.verify(v5.ROOT/'missing',old.ROOT/'data/c064/labels.jsonl')
  self.assertFalse(result['passed']);self.assertIsNone(result['issued_count']);self.assertIn('native phase LogRecord',result['issues'][0])

if __name__=='__main__':unittest.main(verbosity=2)
