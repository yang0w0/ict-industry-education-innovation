"""Small offline contract/control-flow checks; no native process, HTTP or load charge."""
from contextlib import nullcontext
import ast
import itertools
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch

import phase_log_functional_probe_v1 as p
import matrix_workload_v1 as master


class FunctionalPhaseProbe(unittest.TestCase):
    def setUp(self):
        self.parent = p.BASE / 'phase-log-probe-fixtures'
        self.parent.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='offline-', dir=self.parent)
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()
        try: self.parent.rmdir()
        except OSError: pass

    def test_actual_master_first8_is_4_new_4_repeat_no_recycle(self):
        before = {str(path):p.sha(path) for path in (p.BASE/'matrix-001/data/c008/requests.jsonl',p.BASE/'matrix-001/data/c008/labels.jsonl')}
        contents, meta = p.prefix_bytes()
        self.assertEqual((meta['requests'],meta['NEW'],meta['REPEAT']),(8,4,4))
        expected = list(itertools.islice(master.rows(),8))
        for index, content in enumerate(contents):
            self.assertEqual(len(content.splitlines()),8)
            self.assertEqual(content,b''.join(master.line(row[index]) for row in expected))
        self.assertEqual(before,{path:p.sha(Path(path)) for path in before})

    def test_real_native_parser_count8_C2_RP4_has_no_timed_phase(self):
        argv=p.functional_command({'endpoint':'http://127.0.0.1:1/v1/chat/completions','api_key':'offline'},self.root,
            p.BASE/'matrix-001/data/c008/requests.jsonl')
        value=p.validate_cli(argv)
        self.assertEqual((value['phase']['requests'],value['phase']['concurrency'],value['workers'],value['record_processors']),(8,2,2,4))
        self.assertNotIn('--benchmark-duration',argv)
        for flag in ('--export-http-trace','--no-fixed-schedule','--use-server-token-count'):
            self.assertIn(flag,argv)
        with self.assertRaises(ValueError):p.functional_command({},self.root,self.root,1200,2,2)

    def test_owned_runner_tuple_case_scope_and_environment_only(self):
        c=p.controller(); before=c.runner_source(2); after=p.runner_source()
        self.assertIn('count, concurrency, workers = (8, 2, 2)',after)
        self.assertNotIn('count, concurrency, workers = (1200, 2, 2)',after)
        expected=before.replace('count, concurrency, workers = (1200, 2, 2)','count, concurrency, workers = (8, 2, 2)')
        expected=expected.replace("case = 'c002-' + role","case = 'phase-log-gateway-8'")
        expected=expected.replace("'scope': 'exploratory_native_timed_matrix_v4'","'scope': 'nonscore_native_phase_log_functional_v1'")
        expected=expected.replace(f"root / 'checkpoint-{c.tag(2)}.json'","root / 'checkpoint.json'")
        self.assertEqual(ast.dump(ast.parse(after)),ast.dump(ast.parse(expected)))
        out=self.root/'out';out.mkdir()
        with patch.dict(os.environ,{'PYTHONPATH':'previous-value'}):
            runner=p.local_runner(self.root); env=runner.environment(out)
            self.assertEqual(os.environ['PYTHONPATH'],'previous-value')
        self.assertTrue(env['PYTHONPATH'].startswith(str(c.PHASE_SHIM)+os.pathsep+str(c.PACKAGE)+os.pathsep))
        self.assertEqual(env['ROUTECACHE_NATIVE_PHASE_LOG_V1'],'1')
        self.assertEqual(env['ROUTECACHE_NATIVE_END_OBSERVER_V1'],'1')
        self.assertIs(runner.command,p.functional_command)
        self.assertEqual(runner.ROOT,self.root)

    def flow(self, closed_error=None, runner_error=None):
        import json
        (self.root/'protocol.json').write_text('{}',encoding='utf-8')
        (self.root/'c002').mkdir()
        calls=[];events=[]
        class Stack:
            def __init__(inner,*args,**kwargs):
                self.assertEqual(kwargs,{'capacity':1024,'base_name':'nt','owner_root':self.root})
                inner.base=self.root/'c002/nt';calls.append('construct')
            def start_dependencies(inner):calls.append('dependencies')
        def run(stack,root,role,inputs,state,*,pilot):
            self.assertEqual((root,role,inputs,pilot),(self.root,'gateway',self.root/'requests.jsonl',True))
            calls.append('native8')
            (root/'batches'/p.CASE).mkdir(parents=True,exist_ok=False)
            if runner_error:raise runner_error
        bench=types.SimpleNamespace(dispatch_guard=lambda *_:nullcontext(),event=lambda **k:events.append(k),charged=lambda:p.INHERITED,
            live_arm_admission=lambda *a:calls.append('admit'),final_resources=lambda *a:calls.append('resources'))
        acquire=types.SimpleNamespace(close_role_stack=lambda stack,role:calls.append('close'),
            verify_actual_config=lambda *a:{'normalized_config_sha256':'synthetic'},final_role_resources=lambda *a:calls.append('role-resources'))
        graph=types.SimpleNamespace(bench=bench,acquire=acquire,Stack=Stack)
        api=types.SimpleNamespace(graph=lambda:graph)
        with patch.object(p,'ROOT',self.root),patch.object(p,'controller',return_value=api),\
             patch.object(p,'preflight',return_value={}),patch.object(p,'verify_frozen',return_value=({},graph)),\
             patch.object(p,'local_runner',return_value=types.SimpleNamespace(run_arm=run)),patch.object(p,'seal'),\
             patch.object(p,'verify_closed',side_effect=closed_error):
            if closed_error or runner_error:
                with self.assertRaises(RuntimeError):p.execute(self.root)
                state=p.read(self.root/'checkpoint.json')
            else:state=p.execute(self.root)
        charged=[event for event in events if event.get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION']
        self.assertEqual(len(charged),1);self.assertEqual(charged[0]['charged_seconds'],250)
        self.assertEqual(charged[0]['charged_total_seconds'],p.INHERITED+250)
        self.assertEqual(calls.count('native8'),1);self.assertEqual(calls.count('close'),1)
        self.assertTrue((self.root/'dispatch-lock.json').exists());self.assertFalse(state['score_eligible'])
        return state,events

    def test_one_gateway_arm_charge_once_success_is_functional_only(self):
        state,events=self.flow()
        self.assertEqual((state['state'],state['completed_windows'],state['formal_pairs_completed']),('complete',1,0))
        self.assertIs(state['formal_acceptance'],False)

    def test_phase_or_SSE_gate_failure_not_promoted_charge_retained(self):
        state,events=self.flow(closed_error=RuntimeError('synthetic missing PhaseComplete'))
        self.assertEqual((state['state'],state['completed_windows']),('incomplete',0))
        self.assertIn('synthetic missing PhaseComplete',state['failure'])
        self.assertEqual(events[-1]['state'],'incomplete')

    def test_native_failure_closes_only_owned_stack_and_retains_failure(self):
        state,_=self.flow(runner_error=RuntimeError('synthetic native failure'))
        self.assertEqual(state['state'],'incomplete');self.assertIn('synthetic native failure',state['failure'])

    def test_consumed_root_refused_before_preflight_or_charge(self):
        (self.root/'dispatch-lock.json').write_text('{}',encoding='utf-8')
        with patch.object(p,'ROOT',self.root),patch.object(p,'preflight') as preflight,patch.object(p,'controller') as create:
            with self.assertRaisesRegex(RuntimeError,'never repeated'):p.execute(self.root)
            preflight.assert_not_called();create.assert_not_called()

    def test_source_freeze_rejects_missing_required_tap_not_future_matrix_plan(self):
        wrong={'schema':'phase_log_common_source_freeze_v1','source_only_no_execution_admission':True,'script_sha256':{}}
        with patch.object(p,'read',return_value=wrong),patch.object(p,'controller') as create:
            with self.assertRaisesRegex(RuntimeError,'Incomplete mandatory'):p.verify_common()
            create.assert_not_called()


if __name__=='__main__':unittest.main(verbosity=2)
