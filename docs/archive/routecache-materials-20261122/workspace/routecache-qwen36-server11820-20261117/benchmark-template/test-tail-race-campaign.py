import ast
import copy
import hashlib
import json
import os
import pathlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_resource_campaign import SCRIPT, TREE, functions


class TailRaceCampaignTests(unittest.TestCase):
    def test_strict_switch_and_default(self):
        scope = functions('tail_race')
        for raw, expected in [('0', False), ('1', True)]:
            self.assertIs(scope['tail_race'](raw), expected)
        for raw in ['', 'true', 'false', '2', '-1', '1.0', ' 1', '1 ', '01', '１', None, True, 1]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                scope['tail_race'](raw)
        assignment = next(n for n in TREE.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'TAIL_RACE' for t in n.targets))
        self.assertEqual(ast.literal_eval(assignment.value.args[0].args[1]), '0')

    def test_invalid_switch_fails_before_output_or_native_import(self):
        for raw in ['2', 'true', '', ' 1']:
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / 'campaign.py'
                target.write_bytes(SCRIPT.read_bytes())
                (Path(tmp) / 'seed_quality.py').write_text('def require_seed_quality(rows): return None\n', encoding='utf-8')
                env = os.environ.copy()
                env.update(ROUTECACHE_MODEL_SLOTS='16', ROUTECACHE_SERVICE_LIMITS='0,0', ROUTECACHE_TAIL_RACE=raw)
                result = subprocess.run([sys.executable, '-B', str(target)], env=env, capture_output=True, text=True, timeout=5)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('ROUTECACHE_TAIL_RACE must be exactly 0 or 1', result.stderr)
                self.assertNotIn('ModuleNotFoundError', result.stderr)
                self.assertFalse((Path(tmp) / 'results').exists())

    def test_actual_generated_config_overrides_inherited_race(self):
        original = {'server': {}, 'models': [], 'collector': {}, 'prefix': {}, 'metrics': {},
                    'routing': {'queue': {}, 'decode_guard': {}, 'output_pools': {}},
                    'cache': {'singleflight': {'delivery_mode': 'live_fanout', 'max_followers': 99},
                              'l1': {}, 'l2': {}, 'l3': {
                                  'embedding': {}, 'reranker': {}, 'vector_store': {},
                                  'tail_race': {'enabled': True, 'delay_ms': 10, 'max_concurrent': 64,
                                                'max_buffer_bytes': 1048576, 'unknown_old_field': 1}}}}
        before = copy.deepcopy(original)
        for enabled in [False, True]:
            for slots in [4, 16]:
                with self.subTest(enabled=enabled, slots=slots), tempfile.TemporaryDirectory() as tmp:
                    scope = functions('save', 'model_slots', 'service_limits', 'resource_profile', 'configure',
                                      copy=copy, json=json, pathlib=pathlib, MODEL_SLOTS=slots,
                                      SERVICE_LIMITS='0,0', TAIL_RACE=enabled,
                                      ALIAS='qwen3.6-27b-int4', RUN_ID='fixture')
                    path, cfg = scope['configure'](original, Path(tmp), 'C32-G')
                    self.assertEqual(json.loads(path.read_text()), cfg)
                    self.assertEqual(original, before)
                    expected = {'enabled': enabled, 'delay_ms': 250, 'max_concurrent': 4, 'max_buffer_bytes': 65536}
                    self.assertEqual(cfg['cache']['l3']['tail_race'], expected)
                    self.assertEqual(scope['resource_profile']()['tail_race'], expected)
                    self.assertEqual(cfg['cache']['l3']['max_concurrent_queries'], slots)
                    self.assertEqual(cfg['cache']['singleflight'], {'delivery_mode': 'complete_replay', 'max_followers': 99})

    def test_run_identity_includes_switch_and_slots(self):
        assignment = next(n for n in TREE.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'RUN_ID' for t in n.targets))
        identities = set()
        for slots in [4, 16]:
            for enabled in [False, True]:
                scope = {'hashlib': hashlib, 'ROOT': Path('same-root'), 'SERVICE_LIMITS': '0,0', 'MODEL_SLOTS': slots, 'TAIL_RACE': enabled}
                exec(compile(ast.Module(body=[assignment], type_ignores=[]), str(SCRIPT), 'exec'), scope)
                identities.add(scope['RUN_ID'])
        self.assertEqual(len(identities), 4)

    def test_plan_and_window_manifest_record_exact_profile(self):
        main = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == 'main')
        plan = next(n.value for n in main.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'plan' for t in n.targets))
        run = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == 'run_window')
        manifest = next(n.args[1] for n in ast.walk(run) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'save' and len(n.args) > 1 and isinstance(n.args[1], ast.Dict) and any(isinstance(k, ast.Constant) and k.value == 'gateway_sha256' for k in n.args[1].keys))
        for enabled in [False, True]:
            scope = functions('model_slots', 'service_limits', 'resource_profile', MODEL_SLOTS=16, SERVICE_LIMITS='0,0', TAIL_RACE=enabled, RUN_ID='fixture')
            for name, node in [('plan', plan), ('manifest', manifest)]:
                # Evaluate the real audit fields, without calling main or run_window.
                fields = {key.value: value for key, value in zip(node.keys, node.values) if isinstance(key, ast.Constant)}
                for key in ['resource_profile', 'tail_race', 'run_id']:
                    self.assertIn(key, fields, name)
                actual = {key: eval(compile(ast.Expression(fields[key]), str(SCRIPT), 'eval'), scope) for key in ['resource_profile', 'tail_race', 'run_id']}
                self.assertEqual(actual['tail_race'], scope['resource_profile']()['tail_race'])
                self.assertEqual(actual['resource_profile'], scope['resource_profile']())
                self.assertIs(actual['tail_race']['enabled'], enabled)
                self.assertEqual(actual['run_id'], 'fixture')


if __name__ == '__main__':
    unittest.main()
