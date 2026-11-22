"""Only new fair D/O role, direct-cost and direct-prime boundaries; no services/load."""
from collections import defaultdict
import copy,gzip,hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import overlap_do_cost_v1 as cost
import overlap_do_controller_v1 as controller
import overlap_do_verifier_v1 as gate


def stage(rid,units=20):return {'event':'mock_request_stages','request_id':rid,'backend_id':'mock-a','output_unit':'mock_output_work_unit','status':'completed','output_work_units':units,'first_content_elapsed_ms':1,'decode_start_elapsed_ms':1,'generation_done_elapsed_ms':2}
def status(n):return dict(completed=n,failed=0,rejected=0,inflight=0,waiting=0,decoding_tokens=0)


class DirectBoundary(unittest.TestCase):
    def test_native_IDs_and_four_anonymous_primes_close_only_hybrid_scope(self):
        rows={None:[stage(None) for _ in range(4)],'actual-native':[stage('actual-native')]}
        args=({'actual-native':20},[20]*4,rows,status(4),status(5),True)
        value=cost.analyze_direct(*args)
        self.assertTrue(value['passed']);self.assertEqual(value['all_executed_Mock_work_units'],100)
        self.assertTrue(value['native_request_stage_linkage_complete']);self.assertFalse(value['per_request_stage_linkage_complete'])
        self.assertIsNone(value['per_prime_stage_mapping']);self.assertIsNone(value['Gateway_Do_calls'])
        for mutate in ('missing','duplicate','extra','anonymous_missing','prime_units','invalid','fault','counter','quiescence'):
            with self.subTest(mutate=mutate):
                a=list(copy.deepcopy(args))
                if mutate=='missing':a[2].pop('actual-native')
                elif mutate=='duplicate':a[2]['actual-native'].append(stage('actual-native'))
                elif mutate=='extra':a[2]['unexpected']=[stage('unexpected')]
                elif mutate=='anonymous_missing':a[2][None].pop()
                elif mutate=='prime_units':a[1][0]=21
                elif mutate=='invalid':a[2][None][0]['backend_id']='alien'
                elif mutate=='fault':a[2][None][0]['status']='injected_error'
                elif mutate=='counter':a[4]['completed']=4
                else:a[5]=False
                bad=cost.analyze_direct(*a);self.assertFalse(bad['passed']);self.assertFalse(bad['count_complete']);self.assertIsNone(bad['all_executed_Mock_work_units'])

    def test_direct_file_parser_joins_sent_headers_and_anonymous_prime_SSE(self):
        with tempfile.TemporaryDirectory(prefix='DO-cost-offline-') as tmp:
            root=Path(tmp)
            def save(name,value):
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(value),encoding='utf-8');return p
            trace={'metadata':{'x_request_id':'actual-native'},'trace_data':{'request_headers':{'X-Request-ID':'actual-native'},'response_headers':{'X-Mock-Node':'mock-a'},'response_status_code':200},'metrics':{'usage_completion_tokens':{'value':20}}}
            save('artifacts/profile_export.jsonl',trace)
            save('native/prime/result.json',{'arm':'baseline','success':True,'source_requests':4})
            raw=b'data: {"usage":{"completion_tokens":20,"prompt_tokens":3,"total_tokens":23}}\n\ndata: [DONE]\n\n'
            for i in range(1,5):
                save(f'native/prime/source-{i:02}.json',{'source_i':i,'status':200,'sse_done':True,'response_request_id':None,'response_sha256':hashlib.sha256(raw).hexdigest()})
                (root/f'native/prime/source-{i:02}-response.sse.gz').write_bytes(gzip.compress(raw))
            records=[stage(None) for _ in range(4)]+[stage('actual-native')]
            (root/'native/mock.stderr.log').write_text('\n'.join(json.dumps(r) for r in records),encoding='utf-8')
            save('native-snapshots/before/mock-status.txt',status(4));save('native-snapshots/after/mock-status.txt',status(5))
            log=save('backend-quiescence-polls.jsonl',{'status':status(5),'within_frozen_deadlines':True,'received_quiescence_elapsed_seconds':.1,'received_arm_elapsed_seconds':60})
            save('backend-quiescence.json',{'passed':True,'before_Mock_stop':True,'forced_or_stop_to_reduce_work':False,'poll_log':{'path':str(log),'sha256':cost.prior.sha(log)}})
            result={'passed':True,'issued_count':1,'strict_result':{'counts':{'unchanged':1}}}
            with patch.object(cost.prior.strict,'require_closed',return_value=({},None)):
                value=cost.verify(root,result,'direct')
            self.assertTrue(value['passed']);self.assertEqual(value['actual_prime_requests'],4);self.assertEqual(value['unmodified_delivery_scope_counters'],result['strict_result']['counts'])

    def test_gateway_cost_mapping_and_strict_role_arm_boundary(self):
        with patch.object(cost.prior,'verify',return_value={'passed':True}) as original:
            value=cost.verify('batch',{'passed':True},'gateway');original.assert_called_once_with('batch',{'passed':True},'treatment')
            self.assertEqual(value['experiment_role'],'gateway')
        with self.assertRaises(ValueError):cost.verify('batch',{},'control')
        for arm in ('baseline','l3'):
            with patch.object(gate.shared.inherited_probe.GATE,'verify',return_value={'passed':True}) as original:
                self.assertTrue(gate.verify('batch','labels',arm=arm)['passed']);self.assertEqual(original.call_args.kwargs['arm'],arm)
        self.assertEqual(controller.c.ROLES,('direct','gateway'))
        source=controller.runner_source(64)
        self.assertIn("arm = 'baseline' if role == 'direct' else 'l3'",source)
        self.assertIn("base_name='nc' if role=='direct' else 'nt'",controller.adapted_source())
        self.assertEqual(gate.VALUE_GATES,{'ttft_p99_reduction':.5,'all_request_tpot_arithmetic_mean_reduction':.2,'new_window_p99_reduction':.3})

    def test_real_original_baseline_prime_function_still_calls_four_sources(self):
        class Clock:
            def monotonic(self):return 0
        namespace={'time':Clock(),'gzip':gzip,'hashlib':hashlib,'MODEL':'frozen-model'}
        exec(compile(controller.prime_source(),'<same-original-prime-direct-boundary>','exec'),namespace)
        class Stack:
            sources=[{'i':i,'intent_id':str(i),'prompt':str(i),'max_tokens':512,'stream':True} for i in range(1,5)]
            calls=[];rows=[]
            def _request(self,*args,**kwargs):self.calls.append((args,kwargs));return 200,{'X-Mock-Node':'mock-a'},b'data: [DONE]\n\n'
            def _write(self,path,row):self.rows.append((Path(path).name,row))
        with tempfile.TemporaryDirectory(prefix='DO-prime-offline-') as tmp:
            obj=Stack();obj._arm={'arm':'baseline','primed':False,'directory':Path(tmp),'endpoint':'offline','api_key':'offline'}
            result=namespace['prime'](obj,'baseline')
            self.assertEqual(len(obj.calls),4);self.assertEqual(result['source_requests'],4)
            rows=[r for n,r in obj.rows if n.startswith('source-')]
            self.assertEqual(len(rows),4);self.assertTrue(all(r['response_request_id'] is None for r in rows))


if __name__=='__main__':unittest.main(verbosity=2)
