"""Offline regression tests; native fixture integration is a separate command."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import core
import dataset
import analyze
import native
import observe
import bench
import context_probe
import stack_adapter


HERE = Path(__file__).resolve().parent


class PreparationTests(unittest.TestCase):
    def settings(self):
        return json.loads((HERE / 'settings.example.json').read_text(encoding='utf-8'))

    def test_dataset_mix_determinism_and_oracle(self):
        cfg = self.settings()['dataset']
        rows = list(dataset.records(cfg, 'main', blocks=4))
        self.assertEqual(rows, list(dataset.records(cfg, 'main', blocks=4)))
        counts = {k: sum(label['kind'] == k for _, label in rows)
                  for k in ('semantic', 'exact', 'new')}
        self.assertEqual(counts, {'semantic': 36, 'exact': 4, 'new': 40})
        seeds = dict(dataset.anchors(cfg))
        seen_new = set()
        for payload, label in rows:
            self.assertEqual(payload['temperature'], 0)
            self.assertTrue(payload['stream_options']['include_usage'])
            if label['kind'] == 'exact':
                self.assertEqual(payload, seeds[label['intent_id']][0])
            elif label['kind'] == 'semantic':
                self.assertNotEqual(payload['messages'], seeds[label['intent_id']][0]['messages'])
                self.assertEqual(label['answer'], seeds[label['intent_id']][1]['answer'])
            else:
                self.assertNotIn(label['intent_id'], seen_new)
                self.assertNotIn(label['intent_id'], seeds)
                seen_new.add(label['intent_id'])

    def test_export_checksums_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'inputs'
            manifest = dataset.prepare(self.settings()['dataset'], target, blocks=2)
            self.assertTrue(dataset.verify(target))
            self.assertEqual(manifest['main']['rows'], 40)
            with self.assertRaises(FileExistsError):
                dataset.prepare(self.settings()['dataset'], target, blocks=2)
            with (target / 'main.jsonl.gz').open('ab') as stream:
                stream.write(b'tampered')
            with self.assertRaises(ValueError):
                dataset.verify(target)

    def test_three_levels_two_rounds(self):
        plan = core.formal_schedule([8, 16, 32], rounds=2)
        self.assertEqual(len(plan), 12)
        self.assertEqual([p['role'] for p in plan[:4]], ['B', 'G', 'G', 'B'])
        self.assertEqual(sum(p['seconds'] for p in plan), 7200)
        with self.assertRaises(ValueError):
            core.formal_schedule([8, 8, 32], 2)

    def test_native_command_is_raw_sequential_fixed_duration(self):
        cfg = self.settings()
        argv = native.command(cfg, 'B', Path('input.jsonl'), Path('result'), 16, 600, 48000)
        self.assertEqual(argv[argv.index('--custom-dataset-type') + 1], 'raw_payload')
        self.assertEqual(argv[argv.index('--benchmark-duration') + 1], '600')
        self.assertEqual(argv[argv.index('--dataset-sampling-strategy') + 1], 'sequential')
        self.assertIn('--export-http-trace', argv)
        self.assertNotIn('--request-rate', argv)
        self.assertNotIn('--api-key', argv)  # key is read by child from environment

    def test_fairness_rejects_parameter_or_replica_drift(self):
        cfg = self.settings()
        core.validate(cfg, bound=False)
        bad = copy.deepcopy(cfg)
        bad['topology']['G']['engine']['prefix_caching'] = False
        with self.assertRaises(ValueError):
            core.validate(bad, bound=False)
        bad = copy.deepcopy(cfg)
        bad['topology']['G']['frontend_replicas'] = 2
        with self.assertRaises(ValueError):
            core.validate(bad, bound=False)

    def test_stats_exclude_failures_but_count_success_denominator(self):
        rows = [dict(ok=True, ttft_ms=10., tpot_ms=2., itl_ms=2., output_tokens=10,
                     output_tps=500., kind='new', cache_status='MISS', cache_layer='',
                     error='', start_ns=0, end_ns=1_000_000_000, icl_ms=[1., 3.], oracle_ok=True),
                dict(ok=False, ttft_ms=999., tpot_ms=999., itl_ms=999., output_tokens=0,
                     output_tps=None, kind='semantic', cache_status='', cache_layer='',
                     error='timeout', start_ns=0, end_ns=2_000_000_000, icl_ms=[], oracle_ok=None)]
        result = analyze.summarize(rows, issue_seconds=600)
        self.assertEqual(result['success_rate'], .5)
        self.assertEqual(result['metrics']['ttft_ms']['p99'], 10.)
        self.assertEqual(result['counts']['failed'], 1)
        self.assertEqual(result['metrics']['icl_ms']['n'], 2)
        self.assertEqual(result['success_rps_issue_window'], 1 / 600)

    def test_invalid_units_fail_closed_and_single_chunk_no_fake_tpot(self):
        with self.assertRaises(ValueError):
            analyze.metric({'metrics': {'time_to_first_token': {'value': 2, 'unit': 'mystery'}}},
                           'time_to_first_token', 'ms')
        raw = {'status': 200, 'metadata': {'request_start_ns': 100, 'request_end_ns': 200},
               'start_perf_ns': 0, 'responses': [
                   {'perf_ns': 30, 'packets': [{'name': 'data', 'value': json.dumps({
                       'choices': [{'delta': {'content': '{"result": 5}'}, 'finish_reason': 'stop'}],
                       'usage': {'completion_tokens': 8}})}]},
                   {'perf_ns': 40, 'packets': [{'name': 'data', 'value': '[DONE]'}]}]}
        row = analyze.parse_raw(raw, None, {}, None)
        self.assertTrue(row['ok'])
        self.assertIsNone(row['tpot_ms'])
        self.assertEqual(row['icl_ms'], [])

    def test_missing_done_not_silent_success(self):
        raw = {'status': 200, 'metadata': {}, 'responses': [
            {'perf_ns': 30, 'packets': [{'name': 'data', 'value': json.dumps({
                'choices': [{'delta': {'content': 'answer'}, 'finish_reason': 'stop'}]})}]}]}
        row = analyze.parse_raw(raw, None, {}, None)
        self.assertFalse(row['ok'])
        self.assertIn('missing_done', row['error'])

    def test_missing_usage_is_measurement_gap_without_hiding_successful_latency(self):
        raw={'status':200,'metadata':{},'start_perf_ns':0,'responses':[
            {'perf_ns':10,'packets':[{'name':'data','value':json.dumps({'choices':[{'delta':{'content':'answer'},'finish_reason':'stop'}]})}]},
            {'perf_ns':20,'packets':[{'name':'data','value':'[DONE]'}]}]}
        row=analyze.parse_raw(raw,None,{},None)
        self.assertTrue(row['ok'])
        self.assertIn('missing_output_usage',row['measurement_errors'])
        self.assertEqual(analyze.summarize([row],600)['metrics']['ttft_ms']['n'],1)

    def test_conditional_extra_round_and_budget(self):
        self.assertTrue(core.needs_extra([{'ttft_gain': .2}, {'ttft_gain': -.01}], .1))
        self.assertFalse(core.needs_extra([{'ttft_gain': .2, 'tpot_gain':.1, 'throughput_gain':.1},
                                          {'ttft_gain': .21, 'tpot_gain':.1, 'throughput_gain':.1}], .1))
        self.assertFalse(core.can_start(remaining=1100, seconds=600, grace=120, overhead=30, arms=2))
        self.assertTrue(core.can_start(remaining=1600, seconds=600, grace=120, overhead=30, arms=2))

    def test_wrong_answer_is_counted_as_quality_failure_without_hiding_latency(self):
        p = {'messages':[{'role':'user','content':'test'}]}
        label = {dataset.payload_hash(p):{'answer':6,'kind':'semantic','intent_id':'a'}}
        raw = {'payload':p, 'status':200,'metadata':{},'start_perf_ns':0,'responses':[
            {'perf_ns':10,'packets':[{'name':'data','value':json.dumps({'choices':[{'delta':{'content':'{"result":5}'},'finish_reason':'stop'}],
                 'usage':{'completion_tokens':8}})}]},
            {'perf_ns':20,'packets':[{'name':'data','value':'[DONE]'}]}]}
        row=analyze.parse_raw(raw,None,label,None)
        self.assertTrue(row['ok'])
        self.assertFalse(row['oracle_ok'])
        summary=analyze.summarize([row],600)
        self.assertEqual(summary['metrics']['ttft_ms']['n'],1)
        self.assertEqual(summary['counts']['wrong_answer'],1)

    def test_completion_requires_each_mandatory_pair(self):
        pairs=[{'concurrency':c,'round':r,'invalid':False} for c in (1,2,4) for r in (1,2)]
        self.assertTrue(core.complete_matrix(pairs,[1,2,4]))
        pairs[-1]['round']=3
        self.assertFalse(core.complete_matrix(pairs,[1,2,4]))

    def test_prepare_failure_still_finishes(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls=[]
            def hook(cfg,action,role,folder):
                calls.append(action)
                if action=='prepare':
                    raise RuntimeError('half prepared')
            with patch.object(bench,'hooks',hook),patch.object(bench,'guard_factory',return_value=lambda:None):
                with self.assertRaises(RuntimeError):
                    bench.run_arm(self.settings(),'B',1,600,Path(tmp)/'arm',Path(tmp),float('inf'))
            self.assertEqual(calls,['prepare','finish'])

    def test_logs_redact_prompt_and_join_only_measurement_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source.jsonl'
            source.write_text('\n'.join(json.dumps(r) for r in [
                {'request_id':'warm','ttft_ms':999},
                {'request_id':'measured','ttft_ms':10,'prompt':'PRIVATE','Authorization':'SECRET','gen_ms':15}]),encoding='utf-8')
            out=Path(tmp)/'safe.jsonl'
            result=observe.collect_logs({str(source):0},out,{'measured'})
            text=out.read_text(encoding='utf-8')
            self.assertNotIn('PRIVATE',text)
            self.assertNotIn('SECRET',text)
            self.assertNotIn('warm',text)
            self.assertEqual(result['numeric_fields']['ttft_ms']['p99'],10)

    def test_reversed_timestamps_fail_response_validity(self):
        raw={'status':200,'metadata':{'request_start_ns':20,'request_end_ns':10},'responses':[]}
        self.assertIn('reversed_wall_time',analyze.parse_raw(raw,None,{},None)['error'])

    def test_context_probe_preserves_output_headroom(self):
        class CharacterTokenizer:
            def apply_chat_template(self,messages,**kwargs):
                return list(range(sum(len(m['content']) for m in messages)+20))
        rows=context_probe.build(self.settings()['dataset'],CharacterTokenizer(),targets=(4096,16384,32000))
        self.assertEqual(len(rows),3)
        for payload,label in rows:
            self.assertLessEqual(label['tokenized_input_tokens'],label['target_input_tokens'])
            self.assertLessEqual(label['tokenized_input_tokens']+payload['max_tokens'],32768)
            self.assertLess(label['target_input_tokens']-label['tokenized_input_tokens'],100)

    def test_campaign_executes_twelve_mandatory_arms_in_order(self):
        cfg=self.settings()
        cfg=json.loads(json.dumps(cfg).replace('BIND_','TEST_'))
        cfg['campaign']['levels']=[1,2,4]
        calls=[]
        def arm(cfg,role,c,seconds,folder,inputs,deadline,**kwargs):
            calls.append((c,role,seconds))
            return {'valid':True,'success_rate':1,'success_rps_issue_window':1,
                    'metrics':{'ttft_ms':{'p99':10}},'new_generation_tpot_ms':{'p99':2}}
        with tempfile.TemporaryDirectory() as tmp,patch.object(bench,'run_arm',arm),patch.object(bench,'doctor',return_value={}),patch.object(bench,'environment'),patch.object(bench,'event'):
            out=Path(tmp)/'run'
            bench.campaign(cfg,out,Path(tmp))
            result=json.loads((out/'campaign.json').read_text())
        self.assertEqual(calls,[(c,role,600) for c in (1,2,4) for role in ('B','G','G','B')])
        self.assertEqual(result['status'],'COMPLETED')
        self.assertEqual(len(result['pairs']),6)

    def test_doctor_allows_stopped_inactive_frontend(self):
        cfg=json.loads(json.dumps(self.settings()).replace('BIND_','TEST_'))
        cfg['observation'].update(identity_envs=[],identity_files=[str(HERE/'settings.example.json')])
        def scrape(spec,timeout):
            return {'ok':spec['name']!='gateway','samples':[{'name':'metric'}] if spec['name']!='gateway' else None}
        with patch.object(bench.observe,'http_json',side_effect=ConnectionError),patch.object(bench.observe,'gpu',return_value={'ok':True}),\
             patch.object(bench.observe,'scrape',scrape),patch.object(bench.importlib.metadata,'version',return_value='0.13.0'):
            result=bench.doctor(cfg)
        self.assertEqual(result['aiperf'],'0.13.0')
        self.assertTrue(all('DEFER' in v['state'] for v in result['endpoints'].values()))

    def test_stack_adapter_rejects_wrong_actual_engine_replica_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            config=Path(tmp)/'front.yaml'
            config.write_text('cache:\n  enabled: false\n',encoding='utf-8')
            topology=copy.deepcopy(self.settings()['topology']['B'])
            topology['frontend_config_sha256']=core.sha(config)
            topology['frontend_cmd_sha256']=dataset.payload_hash(['-routing=round_robin','-config','/config.yaml'])
            binding={'engine_containers':['a','a'],'roles':{'B':{'topology':topology,'frontend_containers':['front']}},'readiness_timeout_seconds':1}
            inventory={'front':{'Config':{'Cmd':['-routing=round_robin','-config','/config.yaml']},
                                'Mounts':[{'Source':str(config),'Destination':'/config.yaml'}]}}
            with patch.dict('os.environ',{'ROUTECACHE_BENCH_BASELINE_CONFIG':str(config)}),patch.object(stack_adapter,'owned',return_value=inventory):
                with self.assertRaisesRegex(ValueError,'backend replica inventory'):
                    stack_adapter.execute(binding,'prepare','B')


if __name__ == '__main__':
    unittest.main()
