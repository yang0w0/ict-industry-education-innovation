"""Small no-network offline fixtures for O/O scope, lifecycle cost and stop gates."""
import copy
import json
import gzip
import hashlib
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import overlap_cost_gate_v2 as cost
import overlap_oo_controller_v3 as controller
import overlap_oo_verifier_v2 as gate


def stage(rid='miss',status='completed',N=20):
    return {'request_id':rid,'backend_id':'mock-a','status':status,'output_unit':'mock_output_work_unit',
            'output_work_units':N,'queue_wall_ms':0,'queue_end_elapsed_ms':0,'prefill_wall_ms':120,
            'prefill_end_elapsed_ms':120,'decode_start_elapsed_ms':120,
            'generation_done_elapsed_ms':280 if status=='completed' else 0,
            'first_content_elapsed_ms':184 if status=='completed' else -1,'decode_wall_ms':160,
            'decode_sleep_sum_ms':160}


def access(path='MISS',calls=1,enabled=True):
    row={'cache_status':path,'gateway_observation':{'attempts':[{} for _ in range(calls)]}}
    if enabled:
        row.update(semantic_overlap_enabled=True,semantic_overlap_do_calls=calls,
            semantic_overlap_lookup_start_elapsed_ns=1,semantic_overlap_lookup_done_elapsed_ns=3)
        if calls:row.update(semantic_overlap_do_start_elapsed_ns=2,semantic_overlap_do_return_elapsed_ns=5)
        if path=='HIT':row.update(semantic_overlap_cancel_requested_elapsed_ns=4,semantic_overlap_work_released_elapsed_ns=7,
            semantic_overlap_response_close_elapsed_ns=6,semantic_overlap_returned_status=200)
    return row


class BackendCost(unittest.TestCase):
    def evaluate(self,rows=None,stages=None,units=None,prime=(),role='treatment',quiet=True):
        return cost.analyze(rows or {'miss':access()},stages if stages is not None else {'miss':[stage()]},units or {'miss':20},prime,role,quiet)

    def test_MISS_unchanged_and_legal_HIT_cancellation_work_retained(self):
        rows={'miss':access(),'hit':access('HIT')}
        cancelled=stage('hit','cancelled_or_incomplete',3)
        value=self.evaluate(rows,{'miss':[stage()],'hit':[cancelled]})
        self.assertTrue(value['passed']);self.assertTrue(value['count_complete'])
        self.assertEqual(value['all_executed_Mock_work_units'],23)
        self.assertEqual(value['observed_work_units_by_delivery']['HIT'],3)
        self.assertFalse(value['precise_remote_lifetime_complete'])
        hit=next(r for r in value['requests'] if r['request_id']=='hit')
        self.assertIsNone(hit['observed_stage_costs'][0]['decode_wall_ms'])
        self.assertEqual(hit['raw_stage_records'][0]['decode_wall_ms'],160)

    def test_default_zero_is_unknown_but_source_work_counter_zero_is_counted(self):
        zero=stage('hit','cancelled_or_incomplete',0)
        for key in ('prefill_end_elapsed_ms','decode_start_elapsed_ms','generation_done_elapsed_ms','prefill_wall_ms','queue_wall_ms'):zero[key]=0
        zero['decode_wall_ms']=1234
        values=cost.stage_values(zero)
        self.assertIsNone(values['decode_wall_ms']);self.assertIsNone(values['prefill_wall_ms']);self.assertIsNone(values['queue_wall_ms'])
        value=self.evaluate({'hit':access('HIT')},{'hit':[zero]})
        self.assertTrue(value['passed']);self.assertEqual(value['all_executed_Mock_work_units'],0)

    def test_Do_only_is_unknown_never_free_HIT(self):
        value=self.evaluate({'hit':access('HIT')},{})
        self.assertFalse(value['passed']);self.assertFalse(value['count_complete']);self.assertIsNone(value['all_executed_Mock_work_units'])
        self.assertEqual(value['unknown_Do_only_or_stage_only_IDs'],['hit'])
        self.assertIsNone(value['requests'][0]['executed_Mock_units'])

    def test_duplicate_unexpected_error_and_early_release_fail(self):
        cases=[({'miss':access()},{'miss':[stage(),stage()]}),
               ({'miss':access()},{'miss':[stage()],'alien':[stage('alien')]}),
               ({'hit':access('HIT')},{'hit':[stage('hit','capacity_rejected',0)]})]
        for rows,records in cases:self.assertFalse(self.evaluate(rows,records)['passed'])
        row=access('HIT');row['semantic_overlap_work_released_elapsed_ns']=4
        self.assertFalse(self.evaluate({'hit':row},{'hit':[stage('hit','cancelled_or_incomplete',0)]})['passed'])
        self.assertFalse(self.evaluate(quiet=False)['passed'])
        self.assertFalse(self.evaluate(units={'miss':21})['passed'])

    def test_control_HIT_is_not_allowed_Backend_work_and_noncontext_failure_kept(self):
        row=access('HIT',1,False)
        self.assertFalse(self.evaluate({'hit':row},{'hit':[stage('hit')]},role='control')['passed'])
        row=access('HIT');row['semantic_overlap_upstream_failed_before_cache_selection']=True
        self.assertFalse(self.evaluate({'hit':row},{'hit':[stage('hit','cancelled_or_incomplete',0)]})['passed'])

    def test_primes_use_actual_delivery_attempts_and_original_SSE_units(self):
        no_do=access('HIT',0)
        for key in ('semantic_overlap_returned_status','semantic_overlap_response_close_elapsed_ns'):no_do.pop(key,None)
        value=cost.analyze({}, {}, {'prime':20}, ['prime'],'treatment',True,prime_access={'prime':no_do})
        self.assertTrue(value['passed']);self.assertTrue(value['count_complete'])
        self.assertEqual(value['total_known_Do_calls_including_four_primes'],0)
        self.assertEqual(value['all_executed_Mock_work_units'],0)
        real=cost.analyze({}, {'prime':[stage('prime','cancelled_or_incomplete',3)]},{'prime':20},['prime'],'treatment',True,prime_access={'prime':access('HIT')})
        self.assertTrue(real['passed']);self.assertEqual(real['all_executed_Mock_work_units'],3)
        mismatch=cost.analyze({}, {'prime':[stage('prime')]},{'prime':21},['prime'],'treatment',True,prime_access={'prime':access()})
        self.assertFalse(mismatch['passed']);self.assertFalse(mismatch['count_complete']);self.assertIsNone(mismatch['all_executed_Mock_work_units'])
        missing=cost.analyze({}, {'prime':[stage('prime')]},{'prime':20},['prime'],'treatment',True)
        self.assertFalse(missing['passed']);self.assertFalse(missing['count_complete'])

    def test_invalid_emitter_retains_raw_partial_but_not_complete_zero(self):
        record=stage();record['backend_id']='alien'
        value=self.evaluate(stages={'miss':[record]})
        self.assertFalse(value['count_complete']);self.assertIsNone(value['all_executed_Mock_work_units'])
        self.assertEqual(value['known_valid_Mock_work_units_partial'],0)
        self.assertEqual(value['raw_reported_Mock_work_units_including_untrusted'],20)
        self.assertEqual(sum(value['observed_work_units_by_delivery'].values()),value['known_valid_Mock_work_units_partial'])
        self.assertEqual(value['invalid_backend_records'][0]['raw_stage']['output_work_units'],20)


class ScopeAndValue(unittest.TestCase):
    def test_short_namespace_and_retained_failed_v2_bindings(self):
        binding=controller.short_root_binding()
        self.assertEqual(binding['roles_to_fresh_bases'],{'control':'nc','treatment':'nt'})
        self.assertLessEqual(binding['ROOT_characters'],binding['prior_success_ROOT_characters'])
        old=controller.ROOT
        try:
            controller.ROOT=controller.HERE/'oo-002'
            with self.assertRaises(ValueError):controller.short_root_binding()
        finally:controller.ROOT=old
        failure=controller.failed_v2_binding()
        self.assertEqual(failure['retained_activated_failure_charge_seconds'],250)
        self.assertEqual(failure['refunded_seconds'],0)

    def test_real_original_prime_function_adds_only_actual_response_ID_metadata(self):
        class Clock:
            now=0
            def monotonic(self):return self.now
            def sleep(self,n):self.now+=n
            def time_ns(self):return int(self.now*1e9)
        clock=Clock();space={'time':clock,'gzip':gzip,'hashlib':hashlib,'MODEL':'frozen-model'}
        exec(compile(controller.prime_source(),'<original-prime-metadata-offline>','exec'),space)
        class Stack:
            sources=[{'i':i,'intent_id':f'S{i}','prompt':f'q{i}','max_tokens':512,'stream':True} for i in range(1,5)]
            calls=0
            rows=[]
            def _request(self,url,body,key,timeout):
                self.calls+=1
                return 200,{'X-Request-ID':f'actual-response-{self.calls}'},b'data: [DONE]\n\n'
            def _write(self,path,row):self.rows.append((Path(path).name,row))
            def _collection_url(self):return 'offline-no-network'
            def _json(self,url):return {'result':{'points_count':4}}
        with tempfile.TemporaryDirectory(prefix='oo-prime-header-fixture-') as tmp:
            obj=Stack();obj._arm={'arm':'l3','primed':False,'directory':Path(tmp),'endpoint':'offline','api_key':'offline'}
            result=space['prime'](obj,'l3')
            metadata=[row for name,row in obj.rows if name.startswith('source-')]
            self.assertEqual(obj.calls,4);self.assertTrue(result['success'])
            self.assertEqual([r['response_request_id'] for r in metadata],[f'actual-response-{i}' for i in range(1,5)])
            self.assertEqual([r['request']['messages'][0]['content'] for r in metadata],[f'q{i}' for i in range(1,5)])
            self.assertEqual(len(list((Path(tmp)/'prime').glob('*response.sse.gz'))),4)

    def test_role_template_changes_only_explicit_overlap_bool(self):
        b={k:'offline' for k in ('candidate_sha256','binary_sha256','build_receipt_sha256','independent_review_sha256')}
        g=controller.configure_graph(controller._graph(),b)
        obj=g.Stack.__new__(g.Stack)
        obj._arm=None
        obj.role_base_template={'cache':{'l3':{'acquire_timeout_ms':99,'other':'same'}}}
        obj.set_role('control');control=copy.deepcopy(obj.template)
        obj.set_role('treatment');treatment=copy.deepcopy(obj.template)
        self.assertIs(control['cache']['l3'].pop('overlap_upstream'),False)
        self.assertIs(treatment['cache']['l3'].pop('overlap_upstream'),True)
        self.assertEqual(control,treatment)
        self.assertEqual(control['cache']['l3']['acquire_timeout_ms'],2)

    def test_quiescence_actual_zero_and_failure_keep_unknown_no_process_actions(self):
        class Stack:
            _ports={'mock':1}
            _overlap_load_start=time.monotonic()
            def _request(self,*args,**kwargs):return 200,{},b'{"inflight":0,"waiting":0,"decoding_tokens":0}'
        with tempfile.TemporaryDirectory(prefix='oo-quiescent-') as temp:
            result=controller.quiescence(Stack(),Path(temp))
            self.assertTrue(result['passed']);self.assertTrue(result['before_Mock_stop'])
            self.assertFalse(result['forced_or_unverified_terminal_cost'])
            self.assertIsNone(result['unknown_actual_work_units'])
        class Failed(Stack):
            def _request(self,*args,**kwargs):raise OSError('offline fixture missing status')
        with tempfile.TemporaryDirectory(prefix='oo-quiescent-failure-') as temp:
            with self.assertRaisesRegex(RuntimeError,'INVALID cost-incomplete'):controller.quiescence(Failed(),Path(temp))
            result=json.loads((Path(temp)/'backend-quiescence.json').read_text())
            self.assertFalse(result['passed']);self.assertTrue(result['forced_or_unverified_terminal_cost'])
            self.assertIsNone(result['last_observed_status']);self.assertIsNone(result['unknown_actual_work_units'])

    def test_only_C64_two_Gateway_arms_and_preserved_native_CLI(self):
        c=controller.c
        self.assertEqual(c.roles(64),('control','treatment'));self.assertEqual(c.tier(64)['workers'],8)
        self.assertEqual(c.ARM_PREDICTION,450*1024**2);self.assertEqual((c.CHARGE,c.HOLD),(250,14640))
        self.assertEqual(c.LEVELS,(64,))
        source=controller.runner_source(64)
        self.assertIn("arm = 'l3'",source);self.assertIn('stack._overlap_load_start=time.monotonic()',source)
        self.assertIn('forced_or_unverified_terminal_cost=True',source)
        self.assertIn("sample['available_memory_bytes'] < LIMITS['memory_floor_bytes'] + LIMITS['next_action_memory_reserve_bytes']",source)
        argv=c.timed_command({'endpoint':'http://127.0.0.1:1/v1/chat/completions','api_key':'offline'},controller.ROOT/'preview',controller.sealed.ROOT/'data/c064/requests.jsonl',6000,64,8)
        self.assertTrue(c.validate_cli(argv,64)['passed'])
        self.assertFalse(controller.headroom(12*1024**3-1)['admitted'])
        with self.assertRaises(ValueError):c.tier(32)
        with self.assertRaises(ValueError):gate.verify(Path('unused'),Path('unused'),arm='baseline')

    def test_original_gate_missing_terminal_fails_and_no_old_veto_stop(self):
        with patch.object(gate.inherited_probe.GATE.phase_gate,'verify',return_value={'passed':False,'failures':['no terminal']}):
            result=gate.verify(controller.ROOT/'missing',Path('missing'))
        self.assertFalse(result['passed']);self.assertFalse(result['performance_valid'])
        self.assertNotIn('mechanism_coverage',result)

    def test_value_stop_and_throughput_direction(self):
        c={'TTFT_P99_ms':1200,'all_TPOT_mean_ms':20,'NEW_TTFT_P99_ms':1180,'NEW_window_P99_ms':29,
           'native_complete_throughput':30,'REPEAT_hit_fraction':.45}
        t={**c,'TTFT_P99_ms':1180}
        self.assertTrue(gate.value_gate(c,t)['A_screen_passed'])
        self.assertFalse(gate.value_gate(c,{**t,'native_complete_throughput':28})['A_screen_passed'])
        self.assertFalse(gate.value_gate(c,{**t,'TTFT_P99_ms':1195})['A_screen_passed'])
        self.assertFalse(gate.value_gate(c,{**t,'NEW_window_P99_ms':30})['A_screen_passed'])
        self.assertFalse(gate.value_gate(c,{**t,'REPEAT_hit_fraction':.42})['A_screen_passed'])
        self.assertFalse(gate.value_gate(c,t)['project_targets_satisfied'])


if __name__=='__main__':unittest.main(verbosity=2)
