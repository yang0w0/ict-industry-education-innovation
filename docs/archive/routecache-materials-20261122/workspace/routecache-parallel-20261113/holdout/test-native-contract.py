"""Offline native protocol checks; no service or compiler is launched."""
import ast
import json
import unittest
from pathlib import Path
from common import ROOT,read,digest
from prepare_native import differences

class NativeContractTests(unittest.TestCase):
    def test_frozen_build_and_only_one_policy_difference(self):
        plan=read(ROOT/'native/plan-v1/PLAN.json');configs=[]
        for arm in plan['arms']:
            b=read(ROOT/'candidates'/arm['name']/'BINDING.json')
            cfg=read(ROOT/arm['query_config']);seed=read(ROOT/arm['seed_config'])
            self.assertEqual(digest((ROOT/arm['query_config']).read_bytes()),b['files']['config.json'])
            self.assertEqual(differences(seed,cfg),['/cache/read_only'])
            self.assertEqual(cfg['cache']['l3']['score']['threshold'],.7)
            self.assertEqual(cfg['cache']['l3']['score']['margin'],.06)
            self.assertFalse(cfg['cache']['l3']['eviction']['enabled'])
            self.assertFalse(cfg['cache']['l3']['query_memo']['enabled'])
            self.assertEqual(b['files']['gateway.exe'],'a5fe0bc09ae6a2456d6fb9dba8425e332b7c4288ae23e7ad925d154e80c5673b')
            configs.append(cfg)
        configs[1]['cache']['l3']['vector_store']['collection']=configs[0]['cache']['l3']['vector_store']['collection']
        self.assertEqual(differences(*configs),['/cache/l3/answer_guard/enabled'])
    def test_namespace_and_role_separation(self):
        plan=read(ROOT/'native/plan-v1/PLAN.json')
        self.assertEqual(len(set(plan['ports'])),len(plan['ports']))
        self.assertEqual(len({a['collection'] for a in plan['arms']}),2)
        for arm in plan['arms']:
            cfg=read(ROOT/arm['query_config'])
            self.assertTrue(cfg['cache']['read_only'])
            self.assertEqual(cfg['auth']['key_tenants'],{'sk-holdout-main':'holdout-main','sk-holdout-other':'holdout-other'})
            self.assertEqual(cfg['models'][0]['name'],'holdout-eval')
            self.assertEqual(len(cfg['models'][0]['endpoints']),1)
    def test_inherited_judge_is_unmodified(self):
        for item in read(ROOT/'native/plan-v1/VENDOR.json'):
            self.assertEqual(digest((ROOT/'native/plan-v1/vendor'/item['copy']).read_bytes()),item['sha256'])
            self.assertEqual(digest(Path(item['source']).read_bytes()),item['sha256'])
    def test_native_driver_has_valid_syntax(self):
        for name in ['prepare_native.py','native_origin.py','native_run.py','native_evaluate.py']:
            ast.parse((ROOT/name).read_text(encoding='utf-8'))

if __name__=='__main__':unittest.main()
