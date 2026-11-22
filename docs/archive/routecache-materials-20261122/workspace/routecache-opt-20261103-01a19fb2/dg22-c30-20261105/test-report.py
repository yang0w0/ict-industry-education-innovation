"""C30 layout, resource identities, native formulas and independent pair gates."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


def load(name):
    spec=importlib.util.spec_from_file_location('c30_'+name,Path(__file__).with_name(name+'.py'));module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


r=load('report');e=load('evaluate');GIB=1<<30
PLAN={'concurrency':30,'workers':4,'record_processors':2,'issue_seconds':60}
LAUNCH={'argv':['aiperf','--concurrency','30','--workers-max','4','--record-processors','2','--benchmark-duration','60']}
WINDOW={'case':'c030-gateway','concurrency':30}
MARKER={'passed':True,'observed_read_marker_concurrency':{'peak':30}}
RP={'passed':True,'writers':[{'pid':1,'create_time':1.0},{'pid':2,'create_time':2.0}]}


def arm(i):
    candidate=i in (2,3)
    return {'index':i,'variant':'DG22' if candidate else 'B24','configured_concurrency':30,
            'native_TTFT_ms':{'avg':400,'p50':390 if candidate else 400,'p95':470 if candidate else 480,'p99':450 if candidate else 500},
            'groups':{'ALL':{'delivery_TPOT_ms_per_Mock_unit':{'avg':20.4 if candidate else 20}},'NEW':{'delivery_TPOT_ms_per_Mock_unit':{'p99':30}}},
            'native_request_throughput':{'avg':10},'work_units_throughput':500,
            'gateway_cpu_seconds_per_success':.003,'gateway_peak_rss_bytes':100*(1<<20),
            'completion_counts':{'issued':100,'completed_including_errors':100,'successful_complete':100,'native_errors':0,'cancelled':0,'timeouts':0,'failed':0,'missing_request_records':0,'missing_TPOT':0},
            'real_backend_calls':100,'decision_evidence':{'selected_request_records':100,'decisions':100,'selection_interval_ms':{'count':100}},
            'resources':{'issues':[],'inventory_error_samples':0},'observed_read_marker_concurrency':{'peak':30},
            'layout':{'passed':True,**PLAN},'effective_client_layout_witness':{'passed':True,'concurrency':30,'workers':4,'record_processors':2},
            'memory_phases':{'prearm_stable':{'passed':True,'seconds':30,'available_memory_min_bytes':int(13.5*GIB)},'native_start':{'available_memory_bytes':12*GIB,'required_bytes':12*GIB},'native_running_drain_and_export':{'available_memory_min_bytes':int(7.5*GIB)}},
            'strict_initialization_passed':True,'dual_backend_quiescence_passed':True,
            'decode_guard':{'missing_guard_context':0,'phase_population_closed':True,'phase_counts':{'fit':20,'cal':20,'enforce':60}}}


def summary():
    return {'arms':[arm(i) for i in range(1,5)],'common_input_count':50,'common_input_work_mismatches':0,'common_inputs_routed_to_both_nodes':10,
            'jitter_comparison_mismatches':0,'jitter_comparison_covered_inputs':20,'jitter_comparison_cross_node_inputs':10}


def reg():
    return {'pairs':[[1,2],[4,3]],'min_ttft_p99_improvement_fraction':.05,'noise_multiplier':2,'max_baseline_noise_fraction':.05,
            'max_ttft_p50_regression_fraction':.05,'max_ttft_p95_regression_fraction':.03,'max_all_request_mean_tpot_regression_fraction':.03,
            'max_success_rps_regression_fraction':.03,'max_work_units_throughput_regression_fraction':.03,
            'max_gateway_cpu_seconds_per_success_regression_fraction':.10,'max_gateway_peak_rss_regression_fraction':.15}


class C30ReportTests(unittest.TestCase):
    def test_separate_pending_reservations_do_not_double_subtract_charges(self):
        for charged,phase in [(49512,0),(49762,250),(50512,1000)]:
            b=r.budget_display(charged,phase)
            self.assertEqual(b['unreserved_seconds'],20248)
            self.assertEqual(b['C30_pending_seconds'],1000-phase)
        stopped=r.budget_display(49762,250,True)
        self.assertEqual(stopped['C30_unactivated_reservation_released_seconds'],750)
        self.assertEqual(stopped['unreserved_seconds'],20998)

    def test_correct_C30_w4_RP2_accepted_wrong_layouts_rejected(self):
        self.assertTrue(r.validate_layout(PLAN,WINDOW,LAUNCH,MARKER,RP)['passed'])
        for field,bad in [('concurrency',64),('workers',8),('record_processors',4),('issue_seconds',120)]:
            p={**PLAN,field:bad}
            with self.assertRaises(ValueError):r.validate_layout(p,WINDOW,LAUNCH,MARKER,RP)
        for flag,bad in [('--concurrency','64'),('--workers-max','8'),('--record-processors','4')]:
            launch=copy.deepcopy(LAUNCH);launch['argv'][launch['argv'].index(flag)+1]=bad
            with self.assertRaises(ValueError):r.validate_layout(PLAN,WINDOW,launch,MARKER,RP)
        with self.assertRaises(ValueError):r.validate_layout(PLAN,{'case':'c064-gateway','concurrency':30},LAUNCH,MARKER,RP)

    def test_actual_peak_under30_is_stop_not_client_reconfiguration(self):
        with self.assertRaisesRegex(ValueError,'first-arm stop'):r.validate_layout(PLAN,WINDOW,LAUNCH,{'passed':True,'observed_read_marker_concurrency':{'peak':29}},RP)
        bad=copy.deepcopy(RP);bad['writers'].append({'pid':3,'create_time':3})
        with self.assertRaises(ValueError):r.validate_layout(PLAN,WINDOW,LAUNCH,MARKER,bad)

    def test_worker_PID_creation_proof_requires_raw_and_RP_registry_matches(self):
        workers=[{'service_id':f'w{i}','pid':i,'create_time':float(i)} for i in range(1,5)]
        processors=[{'service_id':f'p{i}','pid':i,'create_time':float(i)} for i in range(5,7)]
        proof={'schema':'c30_native_layout_verification_v1','passed':True,'issues':[],'worker_count':4,'record_processor_count':2,
               'actual_worker_pids_with_creation':workers,'actual_record_processor_pids_with_creation':processors}
        registry={'valid':True,'writers':processors};resources=[{'processes':workers+processors}];raw={f'w{i}' for i in range(1,5)}
        self.assertTrue(r.validate_identity_proof(proof,registry,resources,raw)['passed'])
        self.assertFalse(r.validate_identity_proof(proof,registry,resources,{'wrong'})['passed'])
        mismatch=copy.deepcopy(registry);mismatch['writers'][0]['create_time']+=1
        self.assertFalse(r.validate_identity_proof(proof,mismatch,resources,raw)['passed'])

    def test_two_pairs_pass_and_reverse_pair_failure_not_averaged(self):
        s=summary();v=e.evaluate(s,reg(),True,PLAN);self.assertTrue(v['main_quantitative_gate_passed']);self.assertEqual(len(v['comparisons']),16)
        s['arms'][1]['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg']=20
        s['arms'][2]['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg']=20.8
        v=e.evaluate(s,reg(),True,PLAN)
        self.assertFalse(v['main_quantitative_gate_passed']);self.assertIn('pair_2:TPOT_all_request_mean_ms_per_Mock_unit',v['failed_gates'])

    def test_noise_unknown_and_missing_identity_never_pass(self):
        s=summary();s['arms'][3]['native_TTFT_ms']['p99']=550
        self.assertIn('baseline_P99_noise_exceeds_preregistered_limit',e.evaluate(s,reg(),True)['failed_gates'])
        s=summary();s['arms'][1]['gateway_peak_rss_bytes']=None;s['arms'][1]['effective_client_layout_witness']=None
        v=e.evaluate(s,reg(),True)
        self.assertTrue(any(x['status']=='UNKNOWN' for x in v['comparisons']))
        self.assertIn('arm_2:effective_client_process_layout_UNKNOWN_or_failed',v['failed_gates'])

    def test_stricter_runtime_memory_and_initialization_are_binding(self):
        s=summary();p={'memory_gates':{'runtime_available_bytes':8*GIB}}
        self.assertIn('arm_1:runtime_7_5GiB_or_stricter_UNKNOWN_or_failed',e.evaluate(s,reg(),True,p)['failed_gates'])
        s['arms'][2]['strict_initialization_passed']=None;s['arms'][2]['dual_backend_quiescence_passed']=None
        v=e.evaluate(s,reg(),True)
        self.assertIn('arm_3:actual_backend_work_release_UNKNOWN_or_leaked',v['failed_gates'])

    def test_resource_RSS_uses_simultaneous_sums_and_PID_creation(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);batch=root/'batch';batch.mkdir()
            (root/'stable-headroom.json').write_text(json.dumps({'passed':True,'seconds':30,'samples':[{'available':14*GIB}]}))
            (batch/'native-start-headroom.json').write_text(json.dumps({'available':13*GIB,'required':12*GIB,'at_utc':'2026-11-05T00:00:10+00:00'}))
            rows=[]
            for sec,values in [(11,[100,0]),(12,[0,100])]:
                rows.append({'at_utc':f'2026-11-05T00:00:{sec}+00:00','available_memory_bytes':10*GIB,'processes':[{'pid':i+1,'create_time':i+1.0,'role':'gateway','rss':rss} for i,rss in enumerate(values)]})
            (batch/'resources.jsonl').write_text('\n'.join(json.dumps(x) for x in rows))
            value,owned=r.resource_phases(root,batch,{'benchmark_started_at_utc':'2026-11-05T00:00:10+00:00'})
            runtime=value['native_running_drain_and_export']
            self.assertEqual(runtime['owned_process_rss_sum_sample_peak_bytes'],100)
            self.assertEqual(runtime['role_rss_sum_sample_peak_bytes']['gateway'],100)
            self.assertEqual(sum(x['rss_sample_peak_bytes'] for x in owned),200)

    def test_loaded_native_arm_paths_are_C30_not_C64(self):
        with tempfile.TemporaryDirectory() as directory:
            module=r.native_tables(Path(directory),Path(directory)/'campaign')
            constants=' '.join(str(x) for x in module.arm.__code__.co_consts)
            self.assertIn('batches/c030-gateway',constants);self.assertNotIn('batches/c064-gateway',constants)
            outer=r.report_module(Path(directory),{'campaign_root':str(Path(directory)/'campaign')})
            self.assertEqual(outer.ORDER,('B24','DG22','DG22','B24'))

    def test_actual_guard_phases_and_final_choices_ignore_old_lottery(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);batch=root/'batch';(batch/'native').mkdir(parents=True);out=root/'out';out.mkdir()
            records=[];detail=[]
            for i,phase in enumerate(['fit','calibration','evaluation']):
                rid=f'r{i}';chosen='a' if i==0 else 'b'
                ctx={'phase':phase,'warmup':False,'Original':'a','Chosen':chosen,'redirected':i==2,
                     'nodes':[{'instance_id':n,'projected_inflight':15,'supported':i==2} for n in ['a','b']]}
                records.append({'msg':'request','request_id':rid,'backend_id':chosen,'handler_enter_unix_ns':1000000000+i*100000000,
                                'gateway_decision_started_elapsed_ms':0,'gateway_decision_completed_elapsed_ms':1,
                                'gateway_dispatch_started_elapsed_ms':1.1,'first_visible_ttft_ms':50,
                                'decode_guard_decision':ctx,'route_decision_evidence':[{'old_preferred':'a'}]})
                detail.append({'response_request_id':rid,'backend_queue_ms':18,'backend_prefill_ms':12,'backend_decode_ms':23})
            for i in range(4):records.append({'msg':'request','request_id':f'init{i}','backend_id':'a','decode_guard_decision':{'warmup':True,'phase':'initialization'}})
            (batch/'native/gateway.stdout.log').write_text('\n'.join(json.dumps(v) for v in records))
            g,c=r.guard_and_timeline(batch,detail,out,lambda a:{'count':len(a)},'DG22')
            self.assertEqual(g['initialization_requests'],4);self.assertEqual(g['phase_counts'],{'fit':1,'cal':1,'enforce':1})
            self.assertEqual(g['phase_supported_both_nodes']['enforce'],1);self.assertEqual(g['actual_redirects'],1)
            self.assertEqual(g['directions'],[{'from':'a','to':'b','requests':1}]);self.assertEqual(c['longest_run_in_completion_clock_order'],2)


if __name__=='__main__':unittest.main(verbosity=2)
