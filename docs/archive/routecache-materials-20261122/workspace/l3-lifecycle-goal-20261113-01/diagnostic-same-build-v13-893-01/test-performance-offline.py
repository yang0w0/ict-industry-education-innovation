"""Pure files/fake process/API tests; not a bank, handler or native run."""
import copy,json,runpy,subprocess,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'controller-kernel'))
sys.path.insert(0,str(ROOT/'controller-kernel/support'))
from protocol import read,sha,SIGNER
from performance_contract import validate_comparison,same_build_admission,copy_fresh_bank,runtime_bank_fingerprint,bind_runtime_gateway
from performance_runtime import stop_owned_process
from native_engine import NativeEngine,native_log_bytes,BaseEngine
from diagnostic_metrics import diagnostic_summary

class PerformanceContract(unittest.TestCase):
    def setUp(self):
        base=ROOT/'offline-test-temp';base.mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=base)
        self.root=Path(self.temp.name).resolve();assert self.root.is_relative_to(base.resolve())
        self.addCleanup(self.temp.cleanup)
        self.plan=copy.deepcopy(read(ROOT/'PLAN.json'))
        for name in ('OFF','ON'):
            dest=self.root/(name+'.json');dest.write_bytes((ROOT/'configs'/ (name+'.json')).read_bytes())
            self.plan['configs'][name]={'path':str(dest),'sha256':sha(dest)}
        self.log=self.root/'gateway.log';self.log.write_text('synthetic fixture only\n',encoding='utf-8')

    def save(self,path,data):path.write_text(json.dumps(data)+'\n',encoding='utf-8')
    def cfg_change(self,callback):
        for record in self.plan['configs'].values():
            p=Path(record['path']);value=read(p);callback(value);self.save(p,value);record['sha256']=sha(p)

    def test_same_full_cfg_only_diagnostic_switch_admitted_as_design(self):
        self.assertTrue(validate_comparison(self.plan))

    def test_phases_or_any_other_CFG_change_refused(self):
        p=Path(self.plan['configs']['ON']['path']);value=read(p);value['fixture_phase_change']=True
        self.save(p,value);self.plan['configs']['ON']['sha256']=sha(p)
        with self.assertRaisesRegex(ValueError,'full configuration'):validate_comparison(self.plan)

    def test_memo_score_namespace_and_8s_budget_cannot_be_relaxed(self):
        original=copy.deepcopy(self.plan)
        for edit in (lambda c:c['cache']['l3']['query_memo'].update(enabled=True),
                     lambda c:c['cache']['l3']['score'].update(threshold=.6),
                     lambda c:c['server'].update(listen='0.0.0.0:28090')):
            self.plan=copy.deepcopy(original)
            for name,record in self.plan['configs'].items():
                Path(record['path']).write_bytes((ROOT/'configs'/(name+'.json')).read_bytes())
            self.cfg_change(edit)
            with self.assertRaises(ValueError):validate_comparison(self.plan)
        self.plan=copy.deepcopy(original);self.plan['gateway_stop_seconds']=120
        with self.assertRaises(ValueError):validate_comparison(self.plan)

    def test_pending_handler_admission_is_blocked(self):
        self.assertFalse(same_build_admission({'engineering_admission':None},self.plan)['entry_admitted'])

    def test_exact_source_binary_CFG_inputs_and_actual_handler_required(self):
        binding={'source_zip_sha256':'s','source_map_sha256':'m','gateway':{'sha256':'g'},
            'public_inputs':{'sha256':'i'},'public_labels':{'sha256':'l'}}
        handler=self.root/'handler.json'
        self.save(handler,{'status':'PASS','source_zip_sha256':'s','gateway_sha256':'g','OFF':'PASS','ON':'PASS',
                           'lookup_and_final_adoption_separately_checked':True,'fixture_only':True})
        admission={'state':'APPROVED','granted_by_thread':SIGNER,'scope':'diagnostic_switch_engineering_only',
            'source_zip_sha256':'s','source_map_sha256':'m','gateway_sha256':'g','full_cfg_sha256':self.plan['configs']['OFF']['sha256'],
            'inputs_sha256':'i','labels_sha256':'l','actual_handler_evidence':{'path':str(handler),'sha256':sha(handler)},'fixture_only':True}
        p=self.root/'admission.json'
        self.save(p,admission);binding['engineering_admission']={'path':str(p),'sha256':sha(p)}
        self.assertTrue(same_build_admission(binding,self.plan)['entry_admitted'])
        for field in ('source_zip_sha256','gateway_sha256','full_cfg_sha256','inputs_sha256','granted_by_thread'):
            changed=dict(admission,**{field:'wrong'});self.save(p,changed);binding['engineering_admission']['sha256']=sha(p)
            with self.assertRaises(ValueError):same_build_admission(binding,self.plan)
        self.save(handler,{'status':'PASS','source_zip_sha256':'s','gateway_sha256':'g','OFF':'PASS','ON':'PASS'})
        admission['actual_handler_evidence']['sha256']=sha(handler);self.save(p,admission);binding['engineering_admission']['sha256']=sha(p)
        with self.assertRaisesRegex(ValueError,'adoption'):same_build_admission(binding,self.plan)

    def template(self):
        template=self.root/'template';template.mkdir()
        for name in ('storage_path','snapshots_path','temp_path'):(template/name).mkdir()
        p=template/'storage_path/point';p.write_bytes(b'public synthetic bank bytes')
        return template,{'storage_path/point':sha(p)}

    def test_fresh_bank_two_arms_identical_original_bytes(self):
        template,manifest=self.template()
        for name in ('arm1','arm2'):
            out=self.root/name;out.mkdir()
            copied=copy_fresh_bank(template,out/'bank',manifest,out,lambda:1)
            self.assertEqual(copied,manifest)

    def test_old_bank_escape_and_unsealed_source_refused(self):
        template,manifest=self.template();out=self.root/'arm';out.mkdir();bank=out/'bank';bank.mkdir()
        with self.assertRaises(ValueError):copy_fresh_bank(template,bank,manifest,out,lambda:1)
        with self.assertRaises(ValueError):copy_fresh_bank(template,out/'new',{'../outside':'x'},out,lambda:1)
        (template/'storage_path/extra').write_bytes(b'unsealed')
        with self.assertRaises(ValueError):copy_fresh_bank(template,out/'new',manifest,out,lambda:1)
        self.assertFalse((out/'new').exists())

    def test_copy_budget_failure_preserves_partial_bytes_without_startup(self):
        template,manifest=self.template();out=self.root/'arm';out.mkdir()
        times=iter((1,0))
        with self.assertRaisesRegex(ValueError,'budget'):copy_fresh_bank(template,out/'bank',manifest,out,lambda:next(times))
        self.assertTrue((out/'bank').exists())

    def test_runtime_payload_fingerprint_order_stable_and_duplicate_ID_rejected(self):
        points=[{'id':1,'payload':{'scope':'a'}},{'id':2,'payload':{'scope':'b'}}]
        self.assertEqual(runtime_bank_fingerprint(points,2),runtime_bank_fingerprint(points[::-1],2))
        changed=copy.deepcopy(points);changed[0]['payload']['scope']='other'
        self.assertNotEqual(runtime_bank_fingerprint(points,2)['id_payload_sha256'],runtime_bank_fingerprint(changed,2)['id_payload_sha256'])
        with self.assertRaises(ValueError):runtime_bank_fingerprint([points[0],points[0]],2)

    def stop(self,interrupt_delay=0,wait_error=None,log_error=False):
        state={'time':0};proc=Mock(pid=12,args=['gateway.exe'],returncode=0)
        proc.poll.return_value=None
        if wait_error:proc.wait.side_effect=[wait_error,0]
        clock=SimpleNamespace(monotonic=lambda:state['time'],time=lambda:state['time'])
        def interrupt(pid):state['time']+=interrupt_delay;return 0
        log=Mock()
        if log_error:log.close.side_effect=OSError('fake log write')
        captures=[]
        call=lambda:stop_owned_process(proc,log,self.root/'closed.json',interrupt,
            lambda p,d:captures.append(copy.deepcopy(d)),lambda pid:1,lambda p:0,clock)
        return call,proc,log,captures

    def test_actual_stop_helper_8s_not_120_and_overrun_fails(self):
        call,proc,log,rows=self.stop(2);closed=call()
        self.assertEqual(closed['stop_budget_seconds'],8);proc.wait.assert_called_once_with(timeout=6)
        call,proc,log,rows=self.stop(9)
        with self.assertRaises(ValueError):call()
        self.assertEqual(rows[0]['signal_to_exit_seconds'],9);log.close.assert_called_once()

    def test_stop_timeout_forces_cleanup_preserves_failure(self):
        call,proc,log,rows=self.stop(wait_error=subprocess.TimeoutExpired('fake',8))
        with self.assertRaises(ValueError):call()
        proc.kill.assert_called_once();self.assertEqual(proc.wait.call_count,2)
        self.assertTrue(rows[0]['forced']);log.close.assert_called_once()

    def test_wait_or_log_failure_cannot_skip_process_and_receipt_cleanup(self):
        call,proc,log,rows=self.stop(wait_error=OSError('fake wait'))
        with self.assertRaises(ValueError):call()
        proc.kill.assert_called_once();self.assertEqual(proc.wait.call_count,2);self.assertEqual(len(rows),1)
        call,proc,log,rows=self.stop(log_error=True)
        with self.assertRaises(ValueError):call()
        self.assertEqual(len(rows),1);self.assertTrue(rows[0]['cleanup_errors'])

    def test_native_child_file_log_cap_not_only_root_pipe(self):
        folder=self.root/'01-ON/gateway/instance';folder.mkdir(parents=True)
        (folder/'gateway.log').write_bytes(b'x'*(1024**2+1))
        with self.assertRaisesRegex(ValueError,'file-log'):native_log_bytes(self.root,1)

    def test_native_guard_keeps_registry_phase_failure_before_other_work(self):
        captured={}
        def fake_init(engine,root,out,env,expires,limits,guard,budget=None):
            engine.peak={};captured['guard']=guard
        lease=Mock(side_effect=ValueError('withdrawn'))
        with patch.object(BaseEngine,'__init__',fake_init),patch('native_engine.native_log_bytes') as logs:
            NativeEngine(self.root,self.root,{},100,{'log_mib':1},lease)
            with self.assertRaisesRegex(ValueError,'withdrawn'):captured['guard']()
            logs.assert_not_called()

    def test_OFF_zero_private_is_expected_not_missing_and_ordinary_join_retained(self):
        rows=[{'gateway_request_id':'r','success':True,'cache_status':'MISS'}]
        d=diagnostic_summary(rows,[{'request_id':'r'}],'off',self.log)
        self.assertTrue(d['checks_pass']);self.assertEqual(d['private_trace_request_denominator']['expected'],0)
        self.assertEqual(d['private_trace_request_denominator']['missing_expected'],0)
        self.assertEqual(d['ordinary_request_association']['actually_linked'],1)
        self.assertIsNone(d['private_trace_request_denominator']['producer_dropped_requests'])
        self.assertIsNone(d['setup_and_probes']['complete_probe_count'])

    def test_candidate_reject_lookup_HIT_and_final_MISS_remain_distinct(self):
        case=next(c for c in read(ROOT/'fixtures/exporter/controls.json')['cases'] if c['name']=='A_reject_B_pass_request_HIT')
        from export_trace import SCOPES
        for stage in case['stages']:
            if stage['stage']=='query_scopes':stage['query_scope_values']={k:'c'*64 for k in SCOPES}
        d=diagnostic_summary([{'gateway_request_id':'r','success':True,'cache_status':'MISS'}],
            [{'request_id':'r','l3_diagnostic':{'stages':case['stages']}}],'on',self.log)
        self.assertTrue(d['checks_pass']);self.assertTrue(d['requests'][0]['lookup_hit'])
        self.assertFalse(d['requests'][0]['final_adopted_l3']);self.assertEqual(d['requests'][0]['request_lookup_outcome'],'HIT')
        self.assertEqual(d['counts']['lookup_hit_not_final_l3_adoption'],1)
        self.assertIsNone(d['stages']['producer_dropped_events']);self.assertIsNone(d['candidates']['whole_live_scope_universe'])

    def test_OFF_trace_and_ON_plaintext_or_malformed_trace_fail(self):
        rows=[{'gateway_request_id':'r','success':True,'cache_status':'MISS'}]
        for mode,stages in [('off',[{'stage':'entry','diagnostic_version':2}]),
                ('on',[{'stage':'entry','diagnostic_version':2,'model':'plaintext-model'}]),('on',[None])]:
            with self.subTest(mode=mode,stages=stages):
                d=diagnostic_summary(rows,[{'request_id':'r','l3_diagnostic':{'stages':stages}}],mode,self.log)
                self.assertFalse(d['checks_pass'])

    def test_normal_entry_pending_admission_never_calls_machine_controller(self):
        import controller,owned_job
        with patch('performance_contract.verify_package',return_value=({}, {}, {'entry_admitted':False})),\
             patch.object(controller,'main') as main,patch.object(owned_job,'Engine'),\
             patch.object(sys,'argv',['performance_controller.py','run','--grant','consumed-old-ticket']):
            with self.assertRaisesRegex(ValueError,'admission pending'):
                runpy.run_path(str(ROOT/'performance_controller.py'),run_name='__main__')
            main.assert_not_called()

    def test_actual_runtime_CFG_bytes_and_gateway_only_environment_switch(self):
        runtime=self.root/'runtime-config.json';runtime.write_text(json.dumps(read(self.plan['configs']['ON']['path'])),encoding='utf-8')
        gateway=self.root/'gateway.exe';env={'MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS':'0','fixture':'same'}
        info=bind_runtime_gateway([str(gateway),'-config',str(runtime)],gateway,self.plan['configs']['ON'],self.root,env,'on')
        self.assertEqual(info['full_cfg_sha256'],self.plan['configs']['ON']['sha256'])
        self.assertEqual(runtime.read_bytes(),Path(self.plan['configs']['ON']['path']).read_bytes())
        self.assertEqual(env,{'MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS':'1','fixture':'same'})
        self.assertIsNone(bind_runtime_gateway(['other.exe'],gateway,self.plan['configs']['OFF'],self.root,env,'off'))
        self.assertEqual(env['MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS'],'1')

    def test_runtime_CFG_injected_flags_or_path_escape_refused_before_launch(self):
        runtime=self.root/'runtime-config.json';value=read(self.plan['configs']['ON']['path']);value['phases_fixture']=True;self.save(runtime,value)
        gateway=self.root/'gateway.exe'
        with self.assertRaisesRegex(ValueError,'changed full runtime CFG'):
            bind_runtime_gateway([str(gateway),'-config',str(runtime)],gateway,self.plan['configs']['ON'],self.root,{},'on')
        with self.assertRaisesRegex(ValueError,'outside owned'):
            bind_runtime_gateway([str(gateway),'-config',str(self.root.parent/'other.json')],gateway,self.plan['configs']['ON'],self.root,{},'on')

if __name__=='__main__':unittest.main()
