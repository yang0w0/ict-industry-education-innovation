"""New synchronous host handoff only; temporary ledgers and fake services/APIs."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import hashlib
import json
import threading
import time
import unittest

import admit
import core
import host_controller as host
import test_host_controller as fixtures


REVISION=Path(__file__).resolve().parents[1]/'revision-20261107-finance-quota'


class PublishedFixtureProvider:
    """A handoff fixture, not a ledger writer or financial provider substitute."""
    def __init__(self,root,events,*,denied=False,wrong_hash=False):
        self.root,self.events=root,events;self.denied=denied;self.wrong_hash=wrong_hash
        self.ensure_calls=[];self.complete_calls=[];self.close_calls=[]
        transfer=dict(event='PROTECTED_BUDGET_TRANSFER',session_nonce='0'*32,transfer_seconds=635,
            from_bucket='protected',protected_before=11623,protected_after=10988,
            unreserved_before=8165,unreserved_after=8770,C64_reserved_before=1000,C64_reserved_after=1030,
            destinations=[{'bucket':'unreserved','seconds':605,'before':8165,'after':8770},
                          {'bucket':'C64_reserved','seconds':30,'before':1000,'after':1030}],
            total_ceiling=86400)
        charge=dict(event='LOAD_CHARGED_BEFORE_ACTIVATION',phase_id='diag01',session_nonce='0'*32,charged_seconds=650)
        a=json.dumps(transfer).encode();b=json.dumps(charge).encode()
        self.ledger=root/'canonical-temporary-ledger.jsonl';self.ledger.write_bytes(a+b'\n'+b+b'\n')
        self.transfer_sha=hashlib.sha256(a).hexdigest();self.charge_sha=hashlib.sha256(b).hexdigest()
    def ensure_phase(self,item):
        self.ensure_calls.append(item['phase_id']);self.events.append('ensure-start')
        if self.denied:raise PermissionError('actual user financial authorization missing')
        target=Path(item['proof_inputs']['path']);target.parent.mkdir(parents=True,exist_ok=False)
        snapshot=target.parent/'ledger-snapshot.jsonl';snapshot.write_bytes(self.ledger.read_bytes())
        proof=dict(decision='GO',phase_id=item['phase_id'],session_nonce='0'*32,transfer_seconds=635,
            protected_after_transfer=10988,remaining_growth_bytes=184549376,
            transfer_event_ledger_line_sha256=self.transfer_sha,
            post_precharge_ledger=dict(path=str(snapshot),sha256=core.sha(snapshot)),
            phase_payment=dict(phase_id=item['phase_id'],session_nonce='0'*32,charged_seconds=650,ledger_line_sha256=self.charge_sha))
        # The fixture publishes only after its complete temporary snapshot.
        temporary=target.with_suffix('.pending');temporary.write_bytes(json.dumps(proof).encode());temporary.rename(target)
        self.events.append('ensure-complete')
        return dict(path=str(target),sha256='f'*64 if self.wrong_hash else core.sha(target))
    def complete_phase(self,phase,outcome,evidence=None):
        self.complete_calls.append((phase,outcome,evidence));self.events.append(('finance-complete',phase,outcome))
    def close_session(self,reason=None):
        self.close_calls.append(reason);self.events.append('finance-close')


class LifecycleBackend(fixtures.FakeBackend):
    finance_complete=host.NativeBackend.finance_complete
    finance_close=host.NativeBackend.finance_close
    def __init__(self,root,provider,**kwargs):
        super().__init__(root,**kwargs);self.financial_provider=provider;self.events=provider.events
    def finalize_phase(self,binding,closed,native,attestation,stop,outcome):
        phase=binding['phase_id'];self.events.append(('finalize',phase))
        target=self.root/(phase+'-fake-closing.json');target.write_text(json.dumps(dict(phase_id=phase,fake_only=True)),encoding='utf8')
        result=super().finalize_phase(binding,closed,native,attestation,stop,outcome)
        return dict(result,closing_receipt=dict(path=str(target),sha256=core.sha(target)))


class HostFinancialHandoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for index in range(1,1000):
            cls.root=REVISION/('host-handoff-fixtures-run%02d'%index)
            try:cls.root.mkdir(parents=True);break
            except FileExistsError:continue
        else:raise RuntimeError('No fresh retained fixture run')
    def setup_native(self,name,**kwargs):
        root=self.root/name;root.mkdir();events=[];provider=PublishedFixtureProvider(root,events,**kwargs)
        report=root/'diag01/report';report.mkdir(parents=True)
        template=dict(report_root=str(report),write_probe_baseline={'expected_parent':'unused-fake-parent'})
        template_path=root/'template.json';template_path.write_text(json.dumps(template),encoding='utf8')
        item=dict(phase_id='diag01',template=dict(path=str(template_path),sha256=core.sha(template_path)),
            proof_inputs=dict(mode='DEFERRED_EXACT_PATH',path=str(report/'host-resource/precharge-input.json'),sha256=None))
        clock=[1000*10**9]
        def sleep(seconds):clock[0]+=int(seconds*10**9);time.sleep(.001)
        backend=host.NativeBackend(wall=lambda:clock[0],sleep=sleep,financial_provider=provider)
        backend.session=dict(session_nonce='0'*32,deadline_unix_ns=clock[0]+100*10**9)
        backend.manifest={'volumes':[dict(phase_id='diag01',kind=kind,mount_path=str(report),restricted_sid='S-1-5-21-1') for kind in ('data','report')]}
        backend.baseline={'path':'fake-preexisting-baseline','sha256':'a'*64}
        backend.protect_owned_readonly=lambda *args,**kwargs:events.append('ACL-FAKE-ONLY')
        backend.inventory=lambda template:(events.append('inventory-FAKE-ONLY') or dict(complete=True,integrity_passed=True,errors=[]))
        return root,backend,provider,item,events
    def test_host_waits_for_provider_return_then_reads_exact_published_proof_once(self):
        root,backend,provider,item,events=self.setup_native('ordered')
        target=Path(item['proof_inputs']['path']);original=Path.read_bytes;reads=[]
        def guarded_read(path):
            if path==target:
                self.assertIn('ensure-complete',events);self.assertNotIn('inventory-FAKE-ONLY',events)
                reads.append(1);events.append('host-proof-read')
            return original(path)
        with patch.object(host,'CANONICAL_LEDGER',provider.ledger),patch.object(admit,'CANONICAL_LEDGER',provider.ledger),patch.object(Path,'read_bytes',guarded_read),patch('psutil.virtual_memory',return_value=SimpleNamespace(available=16*1024**3)):
            _,proof=backend.prearm(item)
        self.assertEqual(provider.ensure_calls,['diag01']);self.assertEqual(reads,[1])
        self.assertLess(events.index('ensure-complete'),events.index('host-proof-read'))
        self.assertLess(events.index('host-proof-read'),events.index('inventory-FAKE-ONLY'))
        self.assertEqual(proof['host_precharge_input']['sha256'],core.sha(target))
        self.assertEqual(provider.ledger.read_bytes(),Path(proof['post_precharge_ledger']['path']).read_bytes())
    def test_denied_provider_prevents_proof_read_baseline_inventory_and_APIs(self):
        root,backend,provider,item,events=self.setup_native('denied',denied=True)
        target=Path(item['proof_inputs']['path']);original=Path.read_bytes
        def no_early_read(path):
            if path==target:raise AssertionError('Host tried to read before authorized provider publication')
            return original(path)
        with patch.object(Path,'read_bytes',no_early_read),patch.object(backend,'module',side_effect=AssertionError('No API helper')):
            with self.assertRaisesRegex(PermissionError,'authorization missing'):backend.prearm(item)
        self.assertEqual(provider.ensure_calls,['diag01']);self.assertFalse(target.exists())
        self.assertEqual(events,['ensure-start'])
    def test_tampered_return_ref_stops_before_any_prearm_activity(self):
        root,backend,provider,item,events=self.setup_native('tampered-return',wrong_hash=True)
        with self.assertRaisesRegex(RuntimeError,'Published financial proof changed'):backend.prearm(item)
        self.assertEqual(provider.ensure_calls,['diag01']);self.assertNotIn('inventory-FAKE-ONLY',events)
        self.assertNotIn('ACL-FAKE-ONLY',events)
    def packet(self):
        return dict(session=dict(session_nonce='0'*32,deadline_unix_ns=time.time_ns()+1000*10**9),
            plan={'phase_inputs':[{'phase_id':p} for p in host.PHASES]})
    def test_complete_follows_each_finalized_phase_and_close_follows_end_session_once(self):
        root=self.root/'lifecycle';root.mkdir();events=[];provider=PublishedFixtureProvider(root,events)
        backend=LifecycleBackend(root,provider);result=host.HostController(self.packet(),backend).run()
        self.assertEqual(result['state'],'PASS_EXECUTION_ONLY')
        self.assertEqual([(p,o) for p,o,_ in provider.complete_calls],[(p,'PASS') for p in host.PHASES])
        for phase in host.PHASES:self.assertLess(events.index(('finalize',phase)),events.index(('finance-complete',phase,'PASS')))
        end_index=next(i for i,row in enumerate(events) if isinstance(row,tuple) and row[0]=='rpc' and row[1]['type']=='end_session')
        self.assertLess(end_index,events.index('finance-close'));self.assertEqual(provider.close_calls,[None])
    def test_failed_phase_keeps_first_error_calls_FAIL_complete_and_stops_later_phases(self):
        root=self.root/'failed-lifecycle';root.mkdir();events=[];provider=PublishedFixtureProvider(root,events)
        backend=LifecycleBackend(root,provider,failure='scan');result=host.HostController(self.packet(),backend).run()
        self.assertEqual(result['state'],'FAIL');self.assertEqual(result['first_error']['error'],'original scanner failure')
        self.assertEqual([(p,o) for p,o,_ in provider.complete_calls],[('diag01','FAIL')])
        self.assertEqual(provider.close_calls,[result['first_error']]);self.assertEqual(events.count('finance-close'),1)
        self.assertTrue(all(result['phase_results'][p]['state']=='NOT_RUN' for p in host.PHASES[1:]))
    def test_reduced_ordinary_quota_retains_full_nine_phase_fixture(self):
        root=self.root/'new-quota';helper=fixtures.HostAssembly();backend=helper.backend(root);backend.store.total=3276800;results={}
        for phase in host.PHASES:results[phase]=helper.phase(backend,root,phase)[0]
        for name in ('actual-session','session-bootstrap','ordinary-write-probe-baseline','end-session'):
            backend.record(name,dict(fake_only=True,source_table={str(i):'a'*64 for i in range(60)}))
        backend.record('host-result',dict(phase_results=results,fake_only=True))
        self.assertEqual(backend.store.files,48);self.assertEqual(backend.store.used,3145728)
        self.assertLessEqual(backend.store.used,3276800)
        (root/'sizing.json').write_text(json.dumps(dict(fake_only=True,files=48,allocated_bound_bytes=backend.store.used,
            ordinary_limit_bytes=3276800,headroom_bytes=3276800-backend.store.used,production_capacity_proven=False)),encoding='utf8')


class HostDecisionGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for index in range(1,1000):
            cls.root=REVISION/('host-decision-fixtures-run%02d'%index)
            try:cls.root.mkdir();break
            except FileExistsError:continue
        else:raise RuntimeError('No fresh decision fixture run')
    def test_dry_avoids_provider_and_execute_requires_out_of_band_SHA_before_APIs(self):
        root=self.root;package=root/'prep';(package/'executor').mkdir(parents=True);(package/'volume').mkdir()
        decision='a'*64;nonce='0'*32
        def save(name,value):
            path=root/name;path.write_text(json.dumps(value),encoding='utf8');return dict(path=str(path),sha256=core.sha(path))
        seal=save('seal.json',{});manifest=save('manifest.json',dict(session_nonce=nonce,status='MOUNTED_NOT_ACCEPTED',volumes=[{}]*18))
        approval=save('approval.json',dict(package_sha256=seal['sha256'],measurement_contract=True,admin_operations=True,budget_transfer_seconds=635,
            financial_authorization=dict(user_decision_sha256=decision,fake_only=True)))
        # This sealed fixture factory checks forwarding only. The production
        # provider's complete user-record/ledger policy is tested separately.
        provider_source="""class FinancialProvider:
    @classmethod
    def from_packet(cls,packet,*,owner=None):
        if packet['approved_user_decision_sha256'] != packet['approval']['financial_authorization']['user_decision_sha256']:
            raise PermissionError('Out-of-band user reply identity mismatch')
        return cls()
"""
        names=('executor/host_controller.py','executor/financial_provider.py','executor/admit.py','executor/resource_channel.py',
            'executor/phase_worker.py','volume/admin_client.py','volume/restricted_launcher.py')
        table={}
        for name in names:
            path=package/name;path.write_text(provider_source if name.endswith('financial_provider.py') else '# FAKE_ONLY_NOT_EXECUTED\n',encoding='utf8');table[name]=core.sha(path)
        python=package/'fake-python.exe';python.write_bytes(b'FAKE_ONLY_NOT_EXECUTED');items=[]
        for phase in host.PHASES:
            report=root/phase/'report';template=save(phase+'-template.json',dict(phase_id=phase,session_nonce=nonce,package_seal=seal,report_root=str(report)))
            items.append(dict(phase_id=phase,template=template,proof_inputs=dict(mode='DEFERRED_EXACT_PATH',path=str(report/'host-resource/precharge-input.json'),sha256=None),
                worker_python=dict(path=str(python),sha256=core.sha(python))))
        plan=save('plan.json',dict(schema='routecache-host-plan-v1',runtime_admission='APPROVED',phase_inputs=items,
            control_root=str(root/'c32-final-control-20261107'/('host-control-'+nonce))))
        session=save('session.json',dict(schema='routecache-admin-coordinator-v1',phase_order=host.PHASES,session_nonce=nonce,manifest_path=manifest['path'],
            manifest_sha256=manifest['sha256'],max_session_seconds=9800,allow_exact_detach=True,host_plan=plan,execution_admission='APPROVED',
            deadline_unix_ns=time.time_ns()+9800*10**9,package_source=dict(root=str(package),files_sha256=table)))
        with patch.object(host,'ROOT',package),patch('ctypes.WinDLL',side_effect=AssertionError('No API during decision gate')):
            with patch.object(host,'new_financial_provider',side_effect=AssertionError('Dry must not construct provider')):
                self.assertIsNone(host.load_inputs(session,manifest,approval,seal)['approved_user_decision_sha256'])
            with self.assertRaisesRegex(RuntimeError,'out-of-band'):host.load_inputs(session,manifest,approval,seal,execute=True)
            with self.assertRaisesRegex(PermissionError,'reply identity mismatch'):
                host.load_inputs(session,manifest,approval,seal,execute=True,approved_user_decision_sha256='b'*64)
            packet=host.load_inputs(session,manifest,approval,seal,execute=True,approved_user_decision_sha256=decision)
            self.assertEqual(packet['approved_user_decision_sha256'],decision)
            (package/'executor/financial_provider.py').write_text('raise AssertionError("must reject source before exec")',encoding='utf8')
            with self.assertRaisesRegex(RuntimeError,'source binding'):host.new_financial_provider(packet)


class HostActualProviderHandoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for index in range(1,1000):
            cls.root=REVISION/('host-actual-provider-fixtures-run%02d'%index)
            try:cls.root.mkdir();break
            except FileExistsError:continue
        else:raise RuntimeError('No fresh actual-provider temporary run')
    def test_actual_temporary_writer_publishes_before_host_and_failed_close_keeps_charge(self):
        import test_financial_provider as provider_fixtures
        provider,items,_=provider_fixtures.make_provider(self.root/'actual')
        provider_fixtures.provision(provider)
        item=items[0];phase=item['phase_id'];report=provider.receipt_root/phase/'report';report.mkdir(parents=True,exist_ok=True)
        clock=[time.time_ns()]
        def sleep(seconds):clock[0]+=int(seconds*10**9);time.sleep(.001)
        backend=host.NativeBackend(wall=lambda:clock[0],sleep=sleep,financial_provider=provider)
        backend.session=dict(session_nonce=provider.nonce,deadline_unix_ns=clock[0]+100*10**9)
        backend.manifest={'volumes':[dict(phase_id=phase,kind=kind,mount_path=str(report),restricted_sid='S-1-5-21-1') for kind in ('data','report')]}
        backend.baseline={'path':'FAKE_EXISTING_BASELINE_ONLY','sha256':'a'*64}
        backend.protect_owned_readonly=lambda *args,**kwargs:None
        backend.inventory=lambda template:dict(complete=True,integrity_passed=True,errors=[])
        try:
            with patch.object(host,'CANONICAL_LEDGER',provider.ledger),patch.object(admit,'CANONICAL_LEDGER',provider.ledger),patch('psutil.virtual_memory',return_value=SimpleNamespace(available=16*1024**3)),patch('ctypes.WinDLL',side_effect=AssertionError('No service/volume/token APIs in temp finance handoff')):
                _,proof=backend.prearm(item)
            self.assertEqual(proof['phase_id'],'diag01');self.assertEqual(proof['phase_payment']['charged_seconds'],650)
            self.assertEqual(proof['host_precharge_input']['sha256'],core.sha(proof['host_precharge_input']['path']))
            self.assertEqual(Path(proof['post_precharge_ledger']['path']).read_bytes(),provider.ledger.read_bytes())
            self.assertIsNotNone(provider.dispatch_handle)
            closing=self.root/'fake-diag-closing.json';closing.write_text(json.dumps(dict(test_only=True,services_started=0)),encoding='utf8')
            backend.finance_complete('diag01','FAIL',dict(closing_receipt=dict(path=str(closing),sha256=core.sha(closing))))
            backend.finance_close(reason=dict(test_only=True,reason='simulated stage failure'))
            self.assertIsNone(provider.dispatch_handle)
            state=provider._state(provider.ledger.read_bytes())
            self.assertEqual(state['charged'],66492);self.assertEqual(state['active_reserved'],0)
            self.assertEqual(state['stages']['diag01']['outcome'],'FAIL')
            charges=[json.loads(line)['phase_id'] for line in provider.ledger.read_bytes().splitlines() if json.loads(line).get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION' and json.loads(line).get('session_nonce')==provider.nonce]
            self.assertEqual(charges,['provision','diag01'])
        finally:provider.release_dispatch()


class HostBootstrapFinance(unittest.TestCase):
    def test_bootstrap_failure_closes_compatible_lock_and_preserves_first_error(self):
        for secondary_failure in (False,True):
            with self.subTest(secondary_failure=secondary_failure):
                events=[]
                def close(reason=None):
                    events.append(('close',reason))
                    if secondary_failure:raise RuntimeError('secondary finance close failure')
                provider=SimpleNamespace(acquire_dispatch=lambda:events.append('acquire'),close_session=close)
                backend=host.NativeBackend(financial_provider=provider)
                owner=dict(pid=123,creation_filetime_100ns=456,sid='S-1-5-21-1')
                packet=dict(session=dict(controller=dict(pid=None,creation_filetime_100ns=None,sid=owner['sid'])),manifest={})
                original=RuntimeError('original bootstrap source mismatch')
                with patch.object(backend,'ordinary_identity',return_value=owner),patch.object(backend,'module',side_effect=original),patch('ctypes.WinDLL',side_effect=AssertionError('No actual API')):
                    with self.assertRaises(RuntimeError) as raised:backend.bootstrap(packet)
                self.assertIs(raised.exception,original);self.assertEqual(events[0],'acquire');self.assertEqual(len(events),2)
                self.assertIn('original bootstrap source mismatch',events[1][1]['error'])
                if secondary_failure:self.assertIn('secondary finance close failure',backend.bootstrap_finance_close_error)


class HostFullNineFinancial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for index in range(1,1000):
            cls.root=REVISION/('host-full-nine-fixtures-run%02d'%index)
            try:cls.root.mkdir();break
            except FileExistsError:continue
        else:raise RuntimeError('No fresh full-nine temporary run')
    def test_actual_provider_and_host_nine_phase_complete_close_with_reference_evidence(self):
        import test_financial_provider as provider_fixtures
        provider,items,_=provider_fixtures.make_provider(self.root/'actual')
        provider_fixtures.provision(provider)
        clock=[time.time_ns()]
        def sleep(seconds):clock[0]+=int(seconds*10**9);time.sleep(.001)
        native=host.NativeBackend(wall=lambda:clock[0],sleep=sleep,financial_provider=provider)
        native.session=dict(session_nonce=provider.nonce,deadline_unix_ns=clock[0]+9635*10**9)
        native.manifest={'volumes':[dict(phase_id=phase,kind=kind,mount_path=str(provider.scope_root/phase/kind),restricted_sid='S-1-5-21-1')
            for phase in host.PHASES for kind in ('data','report')]}
        native.baseline=dict(path='FAKE_BASELINE_ONLY',sha256='a'*64)
        native.protect_owned_readonly=lambda *args,**kwargs:None
        native.inventory=lambda template:dict(complete=True,integrity_passed=True,errors=[])
        store=core.BoundedReceipts(provider.scope_root/'ordinary-fake-closing',total=3276800)
        class Backend(fixtures.FakeBackend):
            finance_complete=host.NativeBackend.finance_complete
            finance_close=host.NativeBackend.finance_close
            def __init__(self):
                super().__init__(provider.scope_root);self.financial_provider=provider;self.actual_proofs=[]
            def prearm(self,item):
                template,proof=native.prearm(item);self.actual_proofs.append(proof)
                return template,proof
            def bind_phase(self,item,template,proof,started,start):
                binding,request,digest=super().bind_phase(item,template,proof,started,start)
                binding.update(deadline_unix_ns=clock[0]+10*10**9,session_nonce=provider.nonce)
                return binding,request,digest
            def finalize_phase(self,binding,closed,native_result,attestation,stopped,outcome):
                phase=binding['phase_id'];ref=store.save(phase+'-closing.json',dict(phase_id=phase,session_nonce=provider.nonce,state='PASS',fake_services=True))
                return dict(state='PASS',phase_id=phase,session_nonce=provider.nonce,closing_receipt=host.plain_ref(ref),
                    native_summary_detail='FAKE_NATIVE_SUMMARY_MUST_NOT_ENTER_FINANCE_'*256)
        backend=Backend();packet=dict(session=dict(session_nonce=provider.nonce,deadline_unix_ns=native.session['deadline_unix_ns']),plan=dict(phase_inputs=items))
        try:
            with patch.object(host,'CANONICAL_LEDGER',provider.ledger),patch.object(admit,'CANONICAL_LEDGER',provider.ledger),patch('psutil.virtual_memory',return_value=SimpleNamespace(available=16*1024**3)),patch('ctypes.WinDLL',side_effect=AssertionError('No service/volume/token APIs')),patch.object(provider,'complete_phase',wraps=provider.complete_phase) as complete:
                result=host.HostController(packet,backend,wall=lambda:clock[0]).run()
            self.assertEqual(result['state'],'PASS_EXECUTION_ONLY');self.assertTrue(result['finance_provider_managed'])
            self.assertNotIn('ledger_mutations',result)
            self.assertEqual([p['phase_id'] for p in backend.actual_proofs],host.PHASES)
            self.assertEqual(len(complete.call_args_list),9)
            for call in complete.call_args_list:
                ref=call.kwargs['evidence'];self.assertEqual(set(ref),{'path','sha256'});self.assertEqual(core.sha(ref['path']),ref['sha256'])
            self.assertNotIn(b'FAKE_NATIVE_SUMMARY_MUST_NOT_ENTER_FINANCE',provider.ledger.read_bytes())
            self.assertIsNone(provider.dispatch_handle)
            state=provider._state(provider.ledger.read_bytes())
            self.assertEqual({k:state[k] for k in ('charged','unreserved','protected','C64_reserved','active_reserved')},
                dict(charged=75412,unreserved=0,protected=10988,C64_reserved=0,active_reserved=0))
            self.assertTrue(all(state['stages'][p]['outcome']=='PASS' for p in ['provision',*host.PHASES]))
            self.assertTrue(state['terminal']);provider._usage()
            events=[json.loads(line) for line in provider.ledger.read_bytes().splitlines()]
            self.assertEqual(sum(e.get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION' and e.get('session_nonce')==provider.nonce for e in events),10)
            self.assertEqual(sum(e.get('event')=='PROTECTED_BUDGET_TRANSFER' and e.get('session_nonce')==provider.nonce for e in events),1)
            (self.root/'result.json').write_text(json.dumps(dict(test_only=True,host_state=result['state'],phase_order=host.PHASES,
                charged=state['charged'],protected=state['protected'],future_unpaid_stages=0,finance_provider_managed=True,
                service_API_calls=0,real_ledger_writes=0,finance_usage_cap_bytes=376832)),encoding='utf8')
        finally:provider.release_dispatch()
    def test_finance_complete_rejects_changed_closing_before_provider_and_ignores_summary(self):
        path=self.root/'small-closing.json';path.write_text('{"state":"FAKE_PASS"}',encoding='utf8')
        ref=dict(path=str(path),sha256=core.sha(path));calls=[]
        provider=SimpleNamespace(complete_phase=lambda *args,**kwargs:calls.append((args,kwargs)))
        backend=host.NativeBackend(financial_provider=provider)
        backend.finance_complete('diag01','PASS',dict(closing_receipt=ref,native_summary='not a finance event'))
        self.assertEqual(calls,[(('diag01','PASS'),{'evidence':ref})])
        path.with_suffix('.original.json').write_bytes(path.read_bytes());path.write_text('{"state":"TAMPERED"}',encoding='utf8')
        with self.assertRaisesRegex(RuntimeError,'closure source changed'):
            backend.finance_complete('diag01','PASS',dict(closing_receipt=ref,native_summary='not a finance event'))
        self.assertEqual(len(calls),1)


if __name__=='__main__':unittest.main(verbosity=2)
