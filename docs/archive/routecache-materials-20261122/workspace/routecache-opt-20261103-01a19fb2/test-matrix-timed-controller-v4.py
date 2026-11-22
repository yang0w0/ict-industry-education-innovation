"""Three read-only offline C2 expansion checks; no fixture directory/process/HTTP."""
from pathlib import Path
import ast,hashlib,itertools,unittest
import matrix_timed_controller_v2 as previous
import matrix_timed_controller_v4 as c
import matrix_workload_v1 as old_data
import matrix_workload_v2 as extra_data
from unittest.mock import patch
import matrix_timed_verify_v2 as previous_verify
import matrix_timed_verify_v4 as new_verify
import os
import tempfile,shutil

class C2Expansion(unittest.TestCase):
 def test_old_six_tiers_and_source_preserved_only_C2_added_no_parallel_runner(self):
  self.assertEqual(previous.LEVELS,(1,4,8,16,32,64));self.assertEqual(c.LEVELS,(1,2,4,8,16,32,64));self.assertEqual(c.roles(2),('direct','gateway'));self.assertEqual(c.tier(2),{'C':2,'workers':2,'record_processors':4,'cap':1200,'duration':60,'grace':120})
  self.assertEqual(c.sha(c.BASE/'matrix_timed_controller_v2.py'),'ccc74e65e47b7f71e356d7b02fc9061e370ad0358cb4c7befdaf82d00fed56ae');self.assertEqual(c.sha(c.BASE/'matrix_workload_v1.py'),'d267ca7fd51271b740707ff5f84bd02db3aa2dad04d3f123b1f4e338b1aff476')
  def execute_node(file):
   node=next(n for n in ast.parse(file.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='execute')
   for part in ast.walk(node):
    if isinstance(part,ast.ImportFrom) and part.module=='matrix_timed_verify_v4':part.module='matrix_timed_verify_v2'
   return ast.dump(node)
  self.assertEqual(execute_node(c.BASE/'matrix_timed_controller_v2.py'),execute_node(c.BASE/'matrix_timed_controller_v4.py'))
  self.assertEqual(c.tag(2),'c002-v4');self.assertNotEqual(c.paths(c.ROOT,4)[2],c.ROOT/'protocol-c004.json')
 def test_real_C2_native_CLI_cap1200_duration60_workers2_processors4(self):
  data=c.ROOT/'data/c002/requests.jsonl';args=c.timed_command({'endpoint':'http://127.0.0.1:1/v1/chat/completions','api_key':'offline'},c.ROOT/'preview-c2-v4',data,1200,2,2);result=c.validate_cli(args,2)
  self.assertEqual((result['phase']['requests'],result['phase']['concurrency'],result['phase']['duration'],result['phase']['grace_period']),(1200,2,60,120));self.assertEqual((result['workers'],result['record_processors']),(2,4))
  for flag in ('--export-http-trace','--use-server-token-count','--no-fixed-schedule'):self.assertIn(flag,args)
 def test_actual_C2_exact_1200_master_prefix_and_old_C4_audit_compatible(self):
  self.assertIs(extra_data.rows,old_data.rows);self.assertEqual(c.data_binding(c.ROOT/'data/c002',2)['cohorts'],{'NEW':600,'REPEAT':600});self.assertEqual(c.data_binding(c.ROOT/'data/c004',4)['requests'],2400)
  master=list(itertools.islice(old_data.rows(),1200))
  for index,name in enumerate(('requests.jsonl','labels.jsonl')):
   actual=(c.ROOT/'data/c002'/name).read_bytes();self.assertEqual(actual,b''.join(old_data.line(r[index]) for r in master));self.assertEqual(actual,b''.join((c.ROOT/'data/c004'/name).read_bytes().splitlines(keepends=True)[:1200]))
  with self.assertRaises(ValueError):extra_data.materialize(c.ROOT/'must-never-materialize',600)
 def test_C2_gate_accepts_range_but_missing_evidence_fails_closed_old_gate_unchanged(self):
  with patch.object(previous_verify.strict,'require_closed',return_value=({},None)):
   with self.assertRaisesRegex(ValueError,'parameter type/range'):
    previous_verify.verify(c.ROOT/'no-such-C2-evidence',c.ROOT/'data/c002/labels.jsonl',cap=1200,concurrency=2)
   result=new_verify.verify(c.ROOT/'no-such-C2-evidence',c.ROOT/'data/c002/labels.jsonl',cap=1200,concurrency=2)
   self.assertFalse(result['passed']);self.assertTrue(result['issues']);self.assertIsNone(result['issued_count'])
   self.assertTrue(any('FileNotFoundError' in v for v in result['issues']))
   with self.assertRaisesRegex(ValueError,'parameter type/range'):
    new_verify.verify(c.ROOT/'no-such-C2-evidence',c.ROOT/'data/c002/labels.jsonl',cap=1200,concurrency=3)
  self.assertEqual(c.sha(c.BASE/'matrix_timed_verify_v2.py'),new_verify.PRIOR_SHA256)
 def test_C16_native_CLI_unchanged_and_only_phase_capture_environment_added(self):
  before=dict(os.environ)
  runner=c.local_runner(c.ROOT,16)
  parent=c.BASE/'matrix-controller-v4-fixtures';parent.mkdir(exist_ok=True)
  out=Path(tempfile.mkdtemp(prefix='environment-',dir=parent)).resolve()
  def cleanup():
   resolved=out.resolve(strict=True)
   if resolved.parent!=parent.resolve() or not resolved.is_relative_to(c.BASE.resolve()):raise RuntimeError('Fixture cleanup escaped owned root')
   shutil.rmtree(resolved)
  self.addCleanup(cleanup)
  env=runner.environment(out)
  self.assertEqual(os.environ,before)
  self.assertEqual(env['ROUTECACHE_NATIVE_PHASE_LOG_V1'],'1')
  self.assertEqual(env['ROUTECACHE_NATIVE_END_OBSERVER_V1'],'1')
  self.assertEqual(env['PYTHONPATH'].split(os.pathsep)[:2],[str(c.PHASE_SHIM),str(c.PACKAGE)])
  self.assertEqual(Path(env['AIPERF_ARTIFACT_GZIP_ROOT']),out/'artifacts')
  data=c.ROOT/'data/c016/requests.jsonl'
  command=c.timed_command({'endpoint':'http://127.0.0.1:1/v1/chat/completions','api_key':'offline'},out,data,6000,16,16)
  parsed=c.validate_cli(command,16)
  self.assertEqual((parsed['phase']['requests'],parsed['phase']['concurrency'],parsed['phase']['duration'],parsed['phase']['grace_period']),(6000,16,60,120))
  self.assertEqual((parsed['workers'],parsed['record_processors']),(16,4))

if __name__=='__main__':unittest.main(verbosity=2)
