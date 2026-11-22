import ast
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


SCRIPT = Path(__file__).with_name('campaign.py')
TREE = ast.parse(SCRIPT.read_text(encoding='utf-8'))


def functions(*names, **scope):
    if "configure" in names:
        names = tuple(dict.fromkeys((*names, "replica_ports")))
        scope.setdefault("ROOT", SCRIPT.parent)
    selected = [n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name in names]
    if len(selected) != len(names):
        raise AssertionError('Missing tested function')
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(SCRIPT), 'exec'), scope)
    return scope


class ResourceCampaignTests(unittest.TestCase):
    def test_strict_slot_parser(self):
        scope = functions('model_slots')
        for raw, expected in [('4',4),('16',16),('1',1),('64',64)]:
            self.assertEqual(scope['model_slots'](raw), expected)
        for raw in ['0','65','-1','1.5','true',' 16','16 ','１６','',None,True]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                scope['model_slots'](raw)

    def test_invalid_slots_fail_before_output_creation_or_server_import(self):
        for variable, value in [('ROUTECACHE_MODEL_SLOTS','1.5'),('ROUTECACHE_MODEL_SLOTS','65'),('ROUTECACHE_SERVICE_LIMITS','1,1')]:
            with self.subTest(variable=variable,value=value), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp)/'campaign.py'
                target.write_bytes(SCRIPT.read_bytes())
                (Path(tmp)/'seed_quality.py').write_text('def require_seed_quality(rows): return None\n',encoding='utf-8')
                env = os.environ.copy()
                env.update(ROUTECACHE_MODEL_SLOTS='16',ROUTECACHE_SERVICE_LIMITS='0,0',ROUTECACHE_TAIL_RACE='0')
                env[variable] = value
                p = subprocess.run([sys.executable,'-B',str(target)],env=env,capture_output=True,text=True,timeout=5)
                self.assertNotEqual(p.returncode,0)
                self.assertIn('ValueError',p.stderr)
                self.assertNotIn('ModuleNotFoundError',p.stderr)
                self.assertFalse((Path(tmp)/'results').exists())

    def test_actual_configure_preserves_original_and_safety(self):
        original = {'server':{},'models':[], 'collector':{},'prefix':{},'metrics':{},
                    'routing':{'queue':{},'decode_guard':{},'output_pools':{}},
                    'cache':{'l1':{},'l2':{},'l3':{'max_concurrent_queries':4,
                        'complete_lookup_max_workflows':64,'query_budget_ms':1000,
                        'score':{'threshold':.92,'margin':.08},'rerank_candidates':2,
                        'embedding':{'model':'original-embed','timeout_ms':1000},
                        'reranker':{'model':'original-rerank','timeout_ms':1000},
                        'vector_store':{'driver':'qdrant','search_concurrency':32}}}}
        before = copy.deepcopy(original)
        for slots in [4,16]:
            saved=mock.Mock()
            scope=functions('model_slots','service_limits','resource_profile','configure',
                            copy=copy,MODEL_SLOTS=slots,SERVICE_LIMITS='0,0',TAIL_RACE=False,
                            ALIAS='qwen3.6-27b-int4',RUN_ID='fixture',save=saved)
            path,cfg=scope['configure'](original,Path('fixture'),f'C32-G-{slots}')
            self.assertEqual(original,before)
            l3=cfg['cache']['l3']
            self.assertEqual(l3['max_concurrent_queries'],slots)
            self.assertEqual(l3['complete_lookup_max_workflows'],64)
            self.assertEqual(l3['vector_store']['search_concurrency'],32)
            for name in ['embedding','reranker']:
                self.assertEqual(l3[name]['max_concurrent_requests'],0)
                self.assertEqual(l3[name]['timeout_ms'],1000)
                self.assertEqual(l3[name]['model'],before['cache']['l3'][name]['model'])
            self.assertEqual(l3['score'],before['cache']['l3']['score'])
            self.assertEqual(l3['query_budget_ms'],1000)
            self.assertEqual(l3['rerank_candidates'],2)
            self.assertTrue(l3['complete_lookup'])
            saved.assert_called_once_with(path,cfg)

    def test_run_identity_includes_pool_size(self):
        assignment=next(n for n in TREE.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='RUN_ID' for t in n.targets))
        identities=[]
        for slots in [4,16]:
            scope={'hashlib':hashlib,'ROOT':Path('same-root'),'SERVICE_LIMITS':'0,0','MODEL_SLOTS':slots,'TAIL_RACE':False}
            exec(compile(ast.Module(body=[assignment],type_ignores=[]),str(SCRIPT),'exec'),scope)
            identities.append(scope['RUN_ID'])
        self.assertNotEqual(*identities)

    def test_plan_manifest_and_quality_gate_are_audited(self):
        run=next(n for n in TREE.body if isinstance(n,ast.FunctionDef) and n.name=='run_window')
        manifest=next(n.args[1] for n in ast.walk(run) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='save' and len(n.args)>1 and isinstance(n.args[1],ast.Dict) and any(isinstance(k,ast.Constant) and k.value=='gateway_sha256' for k in n.args[1].keys))
        keys={k.value for k in manifest.keys if isinstance(k,ast.Constant)}
        self.assertTrue({'resource_profile','gateway_sha256','gateway_source_snapshot_sha256','service_limits'} <= keys)
        main=next(n for n in TREE.body if isinstance(n,ast.FunctionDef) and n.name=='main')
        self.assertIsInstance(main.body[0],ast.Expr)
        self.assertEqual(main.body[0].value.func.id,'resource_profile')
        plan=next(n.value for n in main.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='plan' for t in n.targets))
        constants={k.value:v for k,v in zip(plan.keys,plan.values) if isinstance(k,ast.Constant)}
        self.assertEqual(ast.literal_eval(constants['concurrency_levels']),[32])
        self.assertEqual(ast.literal_eval(constants['seconds_per_arm']),60)
        self.assertEqual(ast.literal_eval(constants['main_windows']),2)
        self.assertIn('resource_profile',constants)
        prime=next(n for n in TREE.body if isinstance(n,ast.FunctionDef) and n.name=='prime')
        self.assertTrue(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='require_seed_quality' for n in ast.walk(prime)))


if __name__=='__main__':unittest.main()
