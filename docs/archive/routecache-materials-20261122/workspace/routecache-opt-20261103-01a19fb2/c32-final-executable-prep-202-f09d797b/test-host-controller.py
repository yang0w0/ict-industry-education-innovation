"""Changed host orchestration only; fake backend, retained files, no Win32 calls."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import json
import threading
import time
import unittest
import core
import host_controller as host
import admit


HERE=Path(__file__).resolve().parent


def retained_run(prefix):
    for index in range(1,1000):
        path=HERE/(prefix+'-run%02d'%index)
        try:path.mkdir();return path
        except FileExistsError:pass
    raise RuntimeError('Retained fake fixture run slots exhausted')


def transfer_line():
    return json.dumps(dict(event='PROTECTED_BUDGET_TRANSFER',session_nonce='0'*32,transfer_seconds=2787,
        from_bucket='protected',protected_before=14640,protected_after=11853,
        unreserved_before=5848,unreserved_after=8635,total_ceiling=86400)).encode()


class FakeBackend:
    def __init__(self,root,*,failure=None):
        self.root=root;self.failure=failure;self.events=[];self.aborts=[];self.records=[];self.running=False
    def bootstrap(self,p):self.events.append('bootstrap')
    def prearm(self,item):
        self.events.append(('prearm',item['phase_id']));now=time.time_ns()
        if self.failure=='prearm':raise RuntimeError('original prearm failure')
        return {},{'budget_started_unix_ns':now-30*10**9,'prearm_completed_unix_ns':now}
    def send(self,request):
        self.events.append(('rpc',request.copy()));kind=request['type']
        if kind=='phase_start':return dict(type='phase_started',phase=request['phase'],helpers=[],next_seq=request['seq']+1)
        if kind=='phase_stop':return dict(type='phase_stopped' if request['phase_outcome']=='PASS' else 'phase_failed_cleaned',actual_helper_exits=[{'exit_code':0,'forced':False}]*2,next_seq=request['seq']+1)
        return dict(type='failed_session_ended' if self.failure else 'session_ended',next_seq=request['seq']+1)
    def bind_phase(self,item,template,proof,started,start):
        phase=item['phase_id'];self.phase=phase;self.proof=proof
        return dict(phase_id=phase,session_nonce='0'*32,deadline_unix_ns=time.time_ns()+10**9),{'phase':phase},'a'*64
    def capture_diagnostic(self,binding):
        self.events.append('capture')
        if self.failure=='scan':raise RuntimeError('original scanner failure')
    def launch(self,request):
        if self.running:raise AssertionError('Parallel worker launch')
        self.running=True;self.events.append(('launch',request['phase']));self.running=False
        return dict(status='EXITED',exit_code=0,launcher_attestation=dict(worker_pid=123,worker_creation_filetime_100ns=456,
            worker_exit_code=0,all_owned_closed=True,stdio_released=True,forced_job_cleanup=False,
            worker_exit_observed_unix_ns=100,stdio_released_unix_ns=101))
    def worker_finished(self,phase):self.events.append(('finished',phase))
    def read_phase(self,binding):
        return dict(close_passed=True,all_business_closed=True,last_api_end_ns=99,
            first_close_requested_unix_ns=90,cleanup_deadline_unix_ns=time.time_ns()+10**9),None
    def wait_coverage(self,*args):self.events.append('coverage')
    def finalize_phase(self,binding,closed,native,attestation,stop,outcome):return {'state':'PASS' if outcome=='PASS' else 'FAIL'}
    def abort(self,binding,error):self.aborts.append(error.copy())
    def record(self,name,value):self.records.append((name,value))


class HostController(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=retained_run('host-controller-fixtures')
    def packet(self):
        return dict(session=dict(session_nonce='0'*32,deadline_unix_ns=time.time_ns()+1000*10**9),
            plan={'phase_inputs':[{'phase_id':p} for p in host.PHASES]})
    def test_nine_phases_single_order_no_retries_and_only_one_final_end(self):
        backend=FakeBackend(self.root);result=host.HostController(self.packet(),backend).run()
        self.assertEqual(result['state'],'PASS_EXECUTION_ONLY')
        launches=[row[1] for row in backend.events if isinstance(row,tuple) and row[0]=='launch']
        self.assertEqual(launches,host.PHASES);self.assertEqual(backend.events.count('capture'),1)
        requests=[row[1] for row in backend.events if isinstance(row,tuple) and row[0]=='rpc']
        self.assertEqual([r['seq'] for r in requests],list(range(19)))
        self.assertEqual([r['type'] for r in requests],['phase_start','phase_stop']*9+['end_session'])
        self.assertTrue(all(r['launcher_request_sha256']=='a'*64 for r in requests if r['type']=='phase_stop'))
    def test_scanner_first_error_aborts_worker_keeps_later_phases_not_run(self):
        backend=FakeBackend(self.root,failure='scan');result=host.HostController(self.packet(),backend).run()
        self.assertEqual(result['state'],'FAIL');self.assertEqual(result['first_error']['error'],'original scanner failure')
        self.assertEqual(len(backend.aborts),1);self.assertEqual(backend.aborts[0],result['first_error'])
        self.assertTrue(all(result['phase_results'][p]['state']=='NOT_RUN' for p in host.PHASES[1:]))
        requests=[row[1] for row in backend.events if isinstance(row,tuple) and row[0]=='rpc']
        self.assertEqual([r['type'] for r in requests],['phase_start','phase_stop','end_session'])
        self.assertEqual(requests[1]['phase_outcome'],'FAILED');self.assertEqual(requests[1]['first_close_requested_ns'],90)
    def test_prearm_failure_no_phase_activation_and_single_end_cleanup(self):
        backend=FakeBackend(self.root,failure='prearm');result=host.HostController(self.packet(),backend).run()
        self.assertEqual(result['state'],'FAIL');self.assertEqual(result['first_error']['error'],'original prearm failure')
        requests=[row[1] for row in backend.events if isinstance(row,tuple) and row[0]=='rpc']
        self.assertEqual([r['type'] for r in requests],['end_session'])
        self.assertTrue(all(r['state']=='NOT_RUN' for r in result['phase_results'].values()))
    def test_abort_is_create_once_not_overwritten(self):
        directory=self.root/'abort';directory.mkdir();path=directory/'host-abort.json'
        backend=host.NativeBackend();binding=dict(report_root=str(directory),host_abort_path=str(path),phase_id='diag01',session_nonce='0'*32)
        backend.abort(binding,{'error':'first'});before=path.read_bytes();backend.abort(binding,{'error':'second'})
        self.assertEqual(before,path.read_bytes());self.assertEqual(json.loads(before)['first_error']['error'],'first')
    def prearm_backend(self,name,scanner):
        directory=self.root/name;directory.mkdir();clock=[1000*10**9];reads=[]
        def sleep(seconds):clock[0]+=int(seconds*10**9);time.sleep(.001)
        backend=host.NativeBackend(wall=lambda:clock[0],sleep=sleep)
        backend.session={'deadline_unix_ns':clock[0]+100*10**9,'session_nonce':'0'*32}
        backend.manifest={'volumes':[dict(phase_id='diag01',kind=k,mount_path=str(directory),restricted_sid='S-1-5-21-1') for k in ('data','report')]}
        backend.baseline={'path':'fake-existing-baseline','sha256':'a'*64}
        backend.protect_owned_readonly=lambda *args,**kwargs:None
        backend.inventory=scanner;backend.record=lambda *args:None
        template={'write_probe_baseline':{'expected_parent':'fake'},'report_root':str(directory)}
        event=dict(event='LOAD_CHARGED_BEFORE_ACTIVATION',phase_id='diag01',session_nonce='0'*32,charged_seconds=605)
        raw=json.dumps(event).encode();transfer=transfer_line();ledger=directory/'actual-precharge.jsonl';ledger.write_bytes(transfer+b'\n'+raw+b'\n')
        proof={'phase_id':'diag01','session_nonce':'0'*32,'decision':'GO','remaining_growth_bytes':184549376,'transfer_seconds':2787,'protected_after_transfer':11853,
            'transfer_event_ledger_line_sha256':host.hashlib.sha256(transfer).hexdigest(),
            'post_precharge_ledger':{'path':str(ledger),'sha256':core.sha(ledger)},
            'phase_payment':dict(phase_id='diag01',session_nonce='0'*32,charged_seconds=605,ledger_line_sha256=host.hashlib.sha256(raw).hexdigest())}
        target=directory/'host-resource/precharge-input.json';target.parent.mkdir();target.write_text(json.dumps(proof),encoding='utf8')
        backend.financial_provider=SimpleNamespace(ensure_phase=lambda item:dict(path=str(target),sha256=core.sha(target)))
        item={'phase_id':'diag01','template':{'name':'template'},'proof_inputs':{'name':'proof'}}
        def memory():reads.append(clock[0]);return SimpleNamespace(available=16*1024**3)
        return backend,item,template,proof,clock,reads,memory
    def test_prearm_memory_and_single_inventory_share_one45_not_serial75(self):
        ready=threading.Event();calls=[]
        def scanner(template):calls.append(1);ready.wait(1);return {'complete':True,'integrity_passed':True,'errors':[]}
        backend,item,template,proof,clock,reads,memory=self.prearm_backend('parallel-prearm',scanner)
        def reading():
            value=memory()
            if len(reads)>=31:ready.set()
            return value
        with patch.object(host,'load_ref',side_effect=[template,proof]),patch.object(host,'CANONICAL_LEDGER',Path(proof['post_precharge_ledger']['path'])),patch.object(admit,'CANONICAL_LEDGER',Path(proof['post_precharge_ledger']['path'])),patch('psutil.virtual_memory',side_effect=reading):
            _,actual=backend.prearm(item)
        self.assertEqual(calls,[1]);self.assertGreaterEqual(len(reads),31)
        elapsed=actual['prearm_completed_unix_ns']-actual['budget_started_unix_ns']
        self.assertGreaterEqual(elapsed,30*10**9);self.assertLessEqual(elapsed,45*10**9)
    def test_prearm_shared45_timeout_retains_failure_without_scanner_retry(self):
        release=threading.Event();calls=[]
        def scanner(template):calls.append(1);release.wait(1);return {'complete':True,'integrity_passed':True,'errors':[]}
        backend,item,template,proof,clock,reads,memory=self.prearm_backend('prearm-timeout',scanner)
        try:
            with patch.object(host,'load_ref',side_effect=[template,proof]),patch.object(host,'CANONICAL_LEDGER',Path(proof['post_precharge_ledger']['path'])),patch.object(admit,'CANONICAL_LEDGER',Path(proof['post_precharge_ledger']['path'])),patch('psutil.virtual_memory',side_effect=memory):
                with self.assertRaisesRegex(TimeoutError,'Shared45'):backend.prearm(item)
        finally:release.set()
        self.assertEqual(calls,[1]);failure=core.read(backend.phase_evidence['diag01']/'failed-prearm.json')
        self.assertEqual(failure['observed_end_ns'],failure['deadline_ns']);self.assertEqual(failure['scanner_inflight'],'UNKNOWN_NOT_INTERRUPTED')
    def test_native_origin_includes_prearm_and_diag_origin_uses_completion(self):
        backend=FakeBackend(self.root);starts=[];original=backend.bind_phase
        def bind(item,template,proof,started,start):starts.append((item['phase_id'],start,proof));return original(item,template,proof,started,start)
        backend.bind_phase=bind;host.HostController(self.packet(),backend).run()
        self.assertEqual(starts[0][1],starts[0][2]['prearm_completed_unix_ns'])
        self.assertTrue(all(start==proof['budget_started_unix_ns'] for phase,start,proof in starts[1:]))
    def test_record_bytes_retains_exact_original_json_and_group_limit(self):
        root=self.root/'metadata';backend=host.NativeBackend();backend.store=core.BoundedReceipts(root,total=65536)
        raw=b'{"actual": true}\n';ref=backend.record_bytes('native.json',raw)
        self.assertEqual(Path(ref['path']).read_bytes(),raw);self.assertEqual(core.sha(ref['path']),ref['sha256'])
        with self.assertRaisesRegex(RuntimeError,'bound exhausted'):backend.record_bytes('another.json',raw)
        self.assertFalse((root/'another.json').exists())


class HostAssembly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=retained_run('host-assembly-fixtures')
    def save(self,root,name,value):
        path=root/name;path.write_text(json.dumps(value),encoding='utf8');return {'path':str(path),'sha256':core.sha(path)}
    def test_dry_run_and_PREP_execute_rejection_never_construct_native_backend(self):
        root=self.root/'entry';root.mkdir();seal=self.save(root,'seal.json',{})
        nonce='0'*32;manifest=self.save(root,'manifest.json',{'session_nonce':nonce})
        approval=self.save(root,'approval.json',dict(package_sha256=seal['sha256'],measurement_contract=True,admin_operations=True,budget_transfer_seconds=2787))
        items=[];python={'path':str(Path(host.__file__)),'sha256':core.sha(host.__file__)}
        for phase in host.PHASES:
            template=self.save(root,phase+'-template.json',dict(phase_id=phase,session_nonce=nonce,package_seal=seal))
            proof=self.save(root,phase+'-proof.json',dict(phase_id=phase,session_nonce=nonce,decision='GO'))
            items.append(dict(phase_id=phase,template=template,proof_inputs=proof,worker_python=python))
        plan=self.save(root,'plan.json',dict(schema='routecache-host-plan-v1',runtime_admission='PREP_ONLY',phase_inputs=items))
        session=self.save(root,'session.json',dict(schema='routecache-admin-coordinator-v1',phase_order=host.PHASES,session_nonce=nonce,
            manifest_path=manifest['path'],manifest_sha256=manifest['sha256'],max_session_seconds=9635,allow_exact_detach=True,
            execution_admission='PREP_ONLY',host_plan=plan))
        with patch.object(host,'NativeBackend',side_effect=AssertionError('No live backend before admission')) as native:
            self.assertEqual(host.load_inputs(session,manifest,approval,seal)['session']['execution_admission'],'PREP_ONLY')
            with self.assertRaisesRegex(RuntimeError,'PREP/NO_GO'):host.load_inputs(session,manifest,approval,seal,execute=True)
            native.assert_not_called()
        Path(manifest['path']).write_text('{}',encoding='utf8')
        with self.assertRaisesRegex(RuntimeError,'identity changed'):host.load_inputs(session,manifest,approval,seal)
    def phase(self,backend,root,phase):
        parent=root/phase;data=parent/'data';report=parent/'report';data.mkdir(parents=True);report.mkdir()
        now=time.time_ns();closed=dict(phase_id=phase,session_nonce='0'*32,all_owned_closed=True,all_business_closed=True,
            owned_stdio_released=True,first_close_requested_unix_ns=now,cleanup_deadline_unix_ns=now+40*10**9,close_passed=True,last_api_end_ns=now-1)
        (report/'closed.json').write_text(json.dumps(closed),encoding='utf8')
        native=None
        if phase!='diag01':
            refs=[]
            for index in range(6):
                path=data/('source-%d.json'%index);path.write_text('{"fake_only":true}',encoding='utf8');refs.append(dict(path=str(path),sha256=core.sha(path)))
            duration=60 if phase.startswith('c64') else 600
            native=dict(integrity_pass=True,native_protocol_pass=True,remaining_gates=[],all_rows=32,dispatched=32,
                denominators=dict(success=32,error=0,timeout=0,cancelled=0,not_dispatched=0),native_duration_seconds=duration,
                peak_concurrency=64 if phase.startswith('c64') else 32,initialization_inference_count=4,
                ttft_ms=dict(mean=1.,p50=1.,p95=2.,p99=3.),tpot_ms_per_mock_unit=dict(mean=1.,p50=1.,p95=2.,p99=3.),
                success_rps=32/duration,output_mock_units_per_second=1.,source_receipts=refs)
            (report/'native-final.json').write_bytes((json.dumps(native,separators=(',',':'))+'\n').encode())
        binding=dict(phase_id=phase,session_nonce='0'*32,data_root=str(data),report_root=str(report),actual_volumes=[
            dict(kind=kind,backing_path=str(root/(phase+'-'+kind+'.vhd'))) for kind in ('data','report')])
        actual_closed,actual_native=backend.read_phase(binding)
        attestation=dict(worker_exit_code=0,stdio_released=True)
        stopped=dict(type='phase_stopped',actual_helper_exits=[{'exit_code':0,'forced':False}]*2)
        return backend.finalize_phase(binding,actual_closed,actual_native,attestation,stopped,'PASS'),native
    def backend(self,root):
        root.mkdir();backend=host.NativeBackend();backend.session={'controller':{'sid':'S-1-5-21-1'}}
        backend.store=core.BoundedReceipts(root/'metadata',total=3276800)
        identity=dict(file_id=[7,'0'*32],eof_bytes=1024**2+512,allocation_bytes=1024**2+4096,
            fixed_footer=dict(disk_type=2,current_size=1024**2,unique_id_hex='1'*32,footer_sha256='2'*64),identity_source='FAKE_ONLY_NO_VOLUME_API')
        backend.module=lambda name:SimpleNamespace(WindowsBackend=lambda:SimpleNamespace(file_identity=lambda row:identity.copy()))
        return backend
    def test_complete_inner_witness_bundle_and_detached_container_report_adapter(self):
        import reports
        root=self.root/'chain';backend=self.backend(root);result,native=self.phase(backend,root,'c32-p1-d')
        outer=result['source_receipts'];self.assertEqual(len(outer),5)
        self.assertTrue(all(set(ref)=={'path','sha256'} and core.sha(ref['path'])==ref['sha256'] for ref in outer))
        self.assertTrue(all(ref['path'] not in {r['path'] for r in native['source_receipts']} for ref in outer))
        closing=core.read(result['closing_receipt']['path']);summary_ref=closing['native_summary_receipt']
        original=root/'c32-p1-d/report/native-final.json'
        self.assertEqual(Path(summary_ref['path']).read_bytes(),original.read_bytes())
        documents={ref['path']:core.read(ref['path']) for ref in outer}
        self.assertTrue(reports.validate_passing_phase('c32-p1-d',result))
        self.assertTrue(reports.validate_closing_source('c32-p1-d',result,closing,native,documents))
        self.assertEqual(len(closing['native_source_bindings']),6)
        self.assertEqual(len({r['witness']['path'] for r in closing['native_source_bindings']}),1)
    def test_full_nine_phase_fixture_metadata48files_within_one_group_cap(self):
        root=self.root/'sizing';backend=self.backend(root);results={}
        for phase in host.PHASES:results[phase]=self.phase(backend,root,phase)[0]
        for name in ('actual-session','session-bootstrap','ordinary-write-probe-baseline','end-session'):
            backend.record(name,{'fake_only':True,'source_table':{str(i):'a'*64 for i in range(60)}})
        backend.record('host-result',{'phase_results':results,'fake_only':True})
        self.assertEqual(backend.store.files,48)
        self.assertLessEqual(backend.store.used,3276800)
        sizing=dict(fake_only=True,files=backend.store.files,charged_allocation_bound_bytes=backend.store.used,
            logical_bytes=sum(p.stat().st_size for p in backend.store.root.iterdir()),
            limit_bytes=backend.store.total,record_limit_bytes=backend.store.record,allocation_unit_bytes=65536,
            production_capacity_proven=False)
        (root/'offline-sizing.json').write_text(json.dumps(sizing,indent=2),encoding='utf8')


class HostCoverage(unittest.TestCase):
    def test_coverage_uses_actual_work_start_not_prearm_budget_origin(self):
        import resource_channel
        backend=host.NativeBackend();now=time.time_ns()
        binding=dict(phase_id='c32-p1-d',phase_started_unix_ns=now-45*10**9)
        closed=dict(work_started_unix_ns=now-10**9,first_close_requested_unix_ns=now,
            cleanup_deadline_unix_ns=now+20*10**9,last_api_end_ns=now-1)
        attestation=dict(worker_exit_observed_unix_ns=now+1,stdio_released_unix_ns=now+2)
        with patch.object(resource_channel,'wait_verify',return_value={'passed':True}) as waiting:
            backend.wait_coverage(binding,closed,attestation)
            self.assertEqual(waiting.call_args.kwargs['start_ns'],closed['work_started_unix_ns'])
            self.assertEqual(waiting.call_args.kwargs['end_ns'],attestation['stdio_released_unix_ns'])
        del closed['work_started_unix_ns']
        with patch.object(resource_channel,'wait_verify') as waiting:
            with self.assertRaisesRegex(RuntimeError,'work-start'):backend.wait_coverage(binding,closed,attestation)
            waiting.assert_not_called()


class HostFinancial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.root=retained_run('host-financial-fixtures')
    def proof(self):
        event=dict(event='LOAD_CHARGED_BEFORE_ACTIVATION',phase_id='diag01',session_nonce='0'*32,charged_seconds=605)
        raw=json.dumps(event).encode();transfer=transfer_line();path=self.root/'ledger.jsonl';path.write_bytes(transfer+b'\n'+raw+b'\n')
        return dict(phase_id='diag01',session_nonce='0'*32,transfer_seconds=2787,protected_after_transfer=11853,
            transfer_event_ledger_line_sha256=host.hashlib.sha256(transfer).hexdigest(),post_precharge_ledger=dict(path=str(path),sha256=core.sha(path)),
            phase_payment=dict(phase_id='diag01',session_nonce='0'*32,charged_seconds=605,ledger_line_sha256=host.hashlib.sha256(raw).hexdigest()))
    def test_exact_precharge_receipt_before_any_activation(self):
        proof=self.proof()
        with patch.object(host,'CANONICAL_LEDGER',Path(proof['post_precharge_ledger']['path'])),patch.object(admit,'CANONICAL_LEDGER',Path(proof['post_precharge_ledger']['path'])):
            host.verify_precharge(proof,'diag01','0'*32)
            proof['phase_payment']['charged_seconds']=604
            with self.assertRaises(RuntimeError):host.verify_precharge(proof,'diag01','0'*32)
            proof['phase_payment']['charged_seconds']=605;proof['protected_after_transfer']=11898
            with self.assertRaises(RuntimeError):host.verify_precharge(proof,'diag01','0'*32)
    def test_NO_GO_financial_input_prevents_prearm_baseline_or_scanner(self):
        backend=host.NativeBackend();backend.session={'session_nonce':'0'*32}
        proof=self.proof();proof.update(decision='GO',remaining_growth_bytes=184549376)
        proof['phase_payment']['charged_seconds']=604
        report=self.root/'invalid-phase/report';target=report/'host-resource/precharge-input.json';target.parent.mkdir(parents=True);target.write_text(json.dumps(proof),encoding='utf8')
        backend.financial_provider=SimpleNamespace(ensure_phase=lambda item:dict(path=str(target),sha256=core.sha(target)))
        with patch.object(host,'load_ref',return_value={'report_root':str(report)}),patch.object(host,'CANONICAL_LEDGER',Path(proof['post_precharge_ledger']['path'])),patch.object(admit,'CANONICAL_LEDGER',Path(proof['post_precharge_ledger']['path'])),patch.object(backend,'module') as module,patch.object(backend,'inventory') as inventory:
            with self.assertRaises(RuntimeError):backend.prearm(dict(phase_id='diag01',template={},proof_inputs={}))
            module.assert_not_called();inventory.assert_not_called()


class HostDeferred(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.root=retained_run('host-deferred-fixtures')
    def test_current_deferred_input_read_once_and_real_ledger_mismatch_rejected(self):
        helper=HostController();helper.root=self.root
        backend,item,template,proof,clock,reads,memory=helper.prearm_backend('deferred',lambda t:dict(complete=True,integrity_passed=True,errors=[]))
        parent=Path(template['report_root'])/'host-resource';parent.mkdir(exist_ok=True)
        target=parent/'precharge-input.json';raw=json.dumps(proof).encode();target.write_bytes(raw)
        item['proof_inputs']=dict(mode='DEFERRED_EXACT_PATH',path=str(target),sha256=None)
        original=Path.read_bytes;counts=[]
        def read_once(path):
            if path==target:counts.append(1)
            return original(path)
        with patch.object(host,'load_ref',return_value=template),patch.object(host,'CANONICAL_LEDGER',Path(proof['post_precharge_ledger']['path'])),patch.object(admit,'CANONICAL_LEDGER',Path(proof['post_precharge_ledger']['path'])),patch.object(Path,'read_bytes',read_once),patch('psutil.virtual_memory',side_effect=memory):
            _,actual=backend.prearm(item)
        self.assertEqual(counts,[1]);self.assertEqual(actual['host_precharge_input']['sha256'],host.hashlib.sha256(raw).hexdigest())
        fake_master=self.root/'unrelated-ledger.jsonl';fake_master.write_bytes(b'{}\n')
        with patch.object(host,'CANONICAL_LEDGER',fake_master):
            with self.assertRaisesRegex(RuntimeError,'current actual owning ledger'):host.verify_precharge(proof,'diag01','0'*32)
    def test_missing_deferred_current_input_is_not_polled_or_activated(self):
        backend=host.NativeBackend();backend.session={'session_nonce':'0'*32};template={'report_root':str(self.root/'absent')}
        target=Path(template['report_root'])/'host-resource/precharge-input.json'
        backend.financial_provider=SimpleNamespace(ensure_phase=lambda item:dict(path=str(target),sha256='0'*64))
        item=dict(phase_id='diag01',template={},proof_inputs=dict(mode='DEFERRED_EXACT_PATH',path=str(target),sha256=None))
        with patch.object(host,'load_ref',return_value=template),patch.object(backend,'module') as module,patch.object(backend,'sleep') as sleep:
            with self.assertRaises(FileNotFoundError):backend.prearm(item)
            module.assert_not_called();sleep.assert_not_called()


class HostModuleDependencies(unittest.TestCase):
    def test_cross_volume_imports_are_pinned_without_any_WinDLL_call(self):
        backend=host.NativeBackend()
        table={'volume/'+p.name:core.sha(p) for p in (host.ROOT/'volume').glob('*.py')}
        backend.packet={'session':{'package_source':{'files_sha256':table}}}
        with patch('ctypes.WinDLL',side_effect=AssertionError('No API on module import')):
            backend.module('probe_baseline');backend.module('restricted_launcher')
        self.assertIn('worker_token',backend.modules);self.assertIn('windows_backend',backend.modules)
        self.assertEqual(Path(backend.modules['worker_token'].__file__),host.ROOT/'volume/worker_token.py')
        self.assertEqual(Path(backend.modules['windows_backend'].__file__),host.ROOT/'volume/windows_backend.py')


class HostFinanceShared(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.root=retained_run('host-finance-shared-fixtures')
    def test_host_calls_shared_actual_transfer_validator_and_rejects_scalar_only(self):
        helper=HostFinancial();helper.root=self.root;proof=helper.proof();path=Path(proof['post_precharge_ledger']['path'])
        with patch.object(host,'CANONICAL_LEDGER',path),patch.object(admit,'CANONICAL_LEDGER',path),patch.object(admit,'validate_financial_inputs',wraps=admit.validate_financial_inputs) as shared:
            result=host.verify_precharge(proof,'diag01','0'*32)
            self.assertTrue(result['passed']);self.assertEqual((result['transfer_line_index'],result['payment_line_index']),(0,1))
            shared.assert_called_once_with(proof,'diag01','0'*32)
            # Keeping every old scalar/phase fee while removing the real
            # transfer cannot activate baseline, scan, helper or worker.
            path.write_bytes(path.read_bytes().splitlines()[1]+b'\n');proof['post_precharge_ledger']['sha256']=core.sha(path)
            with self.assertRaisesRegex(RuntimeError,'actual protected-budget transfer'):host.verify_precharge(proof,'diag01','0'*32)


if __name__=='__main__':unittest.main(verbosity=2)
