"""Actual retained assembly with process, port and HTTP boundaries mocked."""
from pathlib import Path
import copy,gzip,json,tempfile,uuid
from unittest.mock import patch
import run
import test_paths

class FakeProcess:
    pid=None
    def poll(self):return None

def case(index,configuration,tamper=False):
    fixed,parent,graph=run.retained();calls=[];requests=[];prime_rows=[]
    with tempfile.TemporaryDirectory(dir=run.HERE,prefix='owned-offline-fixture-') as directory:
        fixture=Path(directory).resolve()
        if not fixture.is_relative_to(run.HERE.resolve()):raise AssertionError('Fixture containment')
        root=fixture/f'a{index:02d}';root.mkdir()
        stack=run.assemble_stack(index,root)
        out=root/'batches/c032-gateway';out.mkdir(parents=True)
        table={'mock':41001,'mock-slow':41002,'gateway':41003,'qdrant_http':41004,'qdrant_grpc':41005,'embedding':41006,'reranker':41007}
        def reserve(name):stack._ports[name]=table[name];return table[name]
        def spawn(self,name,argv,directory,ports=(),scope='dependency'):
            record={'name':name,'argv':list(argv),'scope':scope,'stopped':False,'pid':None,'create_time':None,'popen':FakeProcess(),'children':[],'captures':[]}
            if name=='gateway':
                initializer=stack.prime.__func__.__globals__['initialization']
                capture_type=initializer.__globals__['capture'].Read1Capture
                capture=object.__new__(capture_type)
                capture.destination=Path(directory)/'gateway.stdout.log.gz'
                capture.prefix=lambda:{'rows':list(prime_rows),'error':None,'offline_mocked_capture':True}
                record['captures']=[capture]
            self.processes.append(record);calls.append(record);return record
        def request(url,body=None,api_key=None,timeout=15,method=None):
            requests.append({'url':url,'body':copy.deepcopy(body),'method':method})
            if '/v1/chat/completions' in url:
                rid=uuid.uuid4().hex
                prime_rows.append({'request_id':rid,'status':200,'backend_generation_complete':True,'cache_status':'MISS',
                    'gateway_dispatch_attempts_elapsed_ms':[1],'route_decision_evidence':[{}],
                    'backend_id':'mock-a' if len(prime_rows)%2==0 else 'mock-b',
                    'decode_guard_decision':{'sequence':len(prime_rows)+1,'warmup':True,'phase':'initialization'}})
                data=b'data: {"choices":[{"delta":{"content":"offline fixture"}}]}\n\ndata: [DONE]\n\n'
                return 200,{'Content-Type':'text/event-stream','X-Request-Id':rid},data
            return 200,{},json.dumps({'status':'ok','result':{'points_count':0},'inflight':0,'waiting':0,'decoding_tokens':0}).encode()
        stack._reserve=reserve;stack._wait=lambda *args,**kwargs:None
        stack._json=lambda *args,**kwargs:{'status':'ok','result':{'points_count':4},'data':[{'embedding':[0.0]*512}]}
        stack._request=request;stack.stop_arm=lambda:None
        bottom=next(c for c in reversed(type(stack).__mro__) if '_spawn' in c.__dict__)
        with (patch.object(bottom,'_spawn',spawn),patch('subprocess.Popen',side_effect=AssertionError('offline Popen forbidden')),
             patch('socket.create_connection',side_effect=AssertionError('offline network forbidden'))):
            stack.set_role('gateway')
            if tamper:stack.template['cache']['l1']['ttl_seconds']+=1
            stack.start_dependencies()
            try:info=stack.start_arm('l3',out,'c032-gateway')
            except RuntimeError as error:
                if not tamper:raise
                assert 'configuration' in str(error).lower(),str(error)
                assert not any(r['name']=='gateway' for r in calls)
                return {'configuration_tamper_rejected_before_gateway_spawn':True,'actual_services_started':0}
            if tamper:raise AssertionError('Tampered cache threshold was accepted')
            assert [r['name'] for r in calls]==['qdrant','embedding','reranker','mock','mock-slow','gateway'],[r['name'] for r in calls]
            qb=run.read(stack.base/'dependencies/shared-qdrant-config-binding.json')
            assert qb['passed'] and qb['pre_qdrant_spawn'] and qb['config']==run.paths.qdrant_config(root,41004,41005)
            selected=run.runtime_records()[configuration]
            assert calls[-1]['argv'][0]==selected['path']
            for name,base,decode in [('mock',120,8),('mock-slow',240,16)]:
                argv=next(r['argv'] for r in calls if r['name']==name)
                assert argv[argv.index('-base-latency-ms')+1]==str(base)
                assert argv[argv.index('-tpot-ms')+1]==str(decode)
                assert argv.count('-deterministic-request-seed=true')==1
                assert argv[argv.index('-max-inflight')+1]=='1024'
            before=len(requests)
            with patch('time.sleep',return_value=None):stack.prime('l3')
            prime=[q for q in requests[before:] if '/v1/chat/completions' in q['url']]
            assert len(prime)==4,len(prime)
            for q,source in zip(prime,stack.sources):
                assert q['body']['messages']==[{'role':'user','content':source['prompt']}]
                assert q['body']['max_tokens']==source['max_tokens'] and q['body']['stream']==source['stream']
            argv=fixed.command(info,out,run.DATA/'requests.jsonl');resolved=fixed.resolved(argv)
            assert len(resolved['urls'])==1 and resolved['concurrency']==32 and resolved['workers']==4 and resolved['record_processors']==2
            controller=fixed.local_runner(parent,root,stack,'G')
            assert 'c032-' in controller.run_arm.__code__.co_consts
            assert controller._LONG_ACTIVE_LIMIT()==run.ACTIVE[index-1]
            binding=run.read(out/'execution-config-binding-verification.json')
            assert binding['pre_gateway_spawn'] and binding['normalized_sha256']==run.config_sha(run.expected_config(configuration))
            return {'arm_index':index,'arm_label':run.ORDER[index-1],'configuration':configuration,'mocked_spawn_names':[r['name'] for r in calls],
                'expected_binary_sha256':selected['sha256'],'actual_config_normalized_sha256':binding['normalized_sha256'],
                'pre_gateway_spawn_full_config_verified':True,'initialization_requests':4,'initialization_bodies_identical_to_frozen_sources':True,
                'native':resolved,'shared_qdrant_config_binding':qb,'services_started':0,'actual_http_calls':0,'actual_ports_opened':0}

def main():
    if not (run.SUITE/'observer').exists():run.prepare_observer()
    fixed,parent,_=run.retained()
    cases=[]
    for index,configuration in enumerate(run.CONFIGS,1):cases.append(case(index,configuration))
    bad=case(2,'B',tamper=True)
    qconfig=run.paths.qdrant_config(run.paths.formal_arm(1),41004,41005)
    for section,key,value in [('storage','storage_path','wrong-owned-root'),('service','http_port',41008)]:
        changed=copy.deepcopy(qconfig);changed[section][key]=value
        try:run.paths.verify_qdrant_config(changed,run.paths.formal_arm(1),41004,41005)
        except RuntimeError:pass
        else:raise AssertionError('Shared Qdrant binding accepted config drift')
    assert run.expected_config('A')['routing']['decode_guard'].get('mode') is None
    left=copy.deepcopy(run.expected_config('B'));right=run.expected_config('A')
    for key in ('mode','maximum_cells','samples_per_cell'):left['routing']['decode_guard'].pop(key)
    assert left==right
    assert run.forecasts()==[2924431086,2321736201,1587462352,853188503]
    for index in range(1,5):
        run.assert_next(index,run.INITIAL+(index-1)*1300,{'scope':run.SCOPE,'status':'reserved','charged_arm_indices':list(range(1,index))})
    try:run.assert_next(2,run.INITIAL,{'scope':run.SCOPE,'status':'reserved','charged_arm_indices':[]})
    except RuntimeError:pass
    else:raise AssertionError('Duplicate/skip charge sequence accepted')
    class Bench:
        def __init__(self):self.events=[]
        def event(self,**row):self.events.append(row)
        def charged(self):return run.INITIAL+1300
    with tempfile.TemporaryDirectory(dir=run.HERE,prefix='owned-accounting-fixture-') as directory:
        reservation=Path(directory)/'reservation.json';bench=Bench()
        run.save(reservation,{'scope':run.SCOPE,'status':'running','remaining_reserved_seconds':3900})
        ledger=[{'event':'LOAD_CHARGED_BEFORE_ACTIVATION','phase':run.SCOPE,'path':str(run.owned_root(1)),'charged_seconds':1300}]
        with patch.object(run,'RESERVATION',reservation),patch.object(run,'ledger_rows',return_value=ledger):
            closed=run.close_group(bench,'failed','mocked_next_arm_admission_failure')
            assert closed['remaining_reserved_seconds']==0 and closed['unspent_reservation_released_seconds']==3900
            assert closed['charged_seconds_from_this_group']==1300 and 'charged_seconds' not in bench.events[0]
        assert run.LEDGER.is_file() # real ledger read-only; fixture event sink above is private memory
    archiver=run.load('_execution_offline_archiver',run.HERE/'archive_own.py')
    with tempfile.TemporaryDirectory(dir=run.HERE,prefix='owned-archive-fixture-') as directory:
        fixture=Path(directory).resolve();campaign=fixture/'campaign';root=campaign/'a01';stackbase=root/'c032/nt'
        qdrant=stackbase/'dependencies/qdrant-storage';qdrant.mkdir(parents=True)
        batch=root/'batches/c032-gateway';batch.mkdir(parents=True)
        payload=b'offline exact archive fixture\n';(qdrant/'fixture-page.dat').write_bytes(payload)
        (qdrant/'retain.dat').write_bytes(b'x'*64)
        run.save(batch/'dual-backend-quiescence.json',{'passed':True,'before_stop':True})
        with patch.object(archiver,'CAMPAIGN',campaign),patch.object(archiver,'closed_producers',return_value=[]),patch.object(archiver,'MAX_SOURCE',32):
            entries=archiver.archive(root,stackbase)
            assert len(entries)==1 and gzip.decompress((qdrant/'fixture-page.dat.gz').read_bytes())==payload
            assert not (qdrant/'fixture-page.dat').exists() and (qdrant/'retain.dat').exists()
            try:archiver.archive(run.BASE/'l32fx/a02',stackbase)
            except ValueError:pass
            else:raise AssertionError('Historical archive root accepted')
    rejected=[]
    preview=fixed.command({'endpoint':'http://127.0.0.1:41003/v1/chat/completions','api_key':'offline','model':'DeepSeek33BV3'},run.HERE/'not-created',run.DATA/'requests.jsonl')
    for flag,value in [('--concurrency','30'),('--workers-max','8'),('--record-processors','4'),('--benchmark-duration','60'),('--request-count','6000')]:
        changed=list(preview);changed[changed.index(flag)+1]=value
        try:fixed.resolved(changed)
        except ValueError:rejected.append(flag)
        else:raise AssertionError('Native drift accepted: '+flag)
    result={'passed':True,'actual_services_started':0,'actual_http_calls':0,'actual_ports_opened':0,'ledger_or_reservation_mutations':0,
        'cases':cases,'configuration_tamper':bad,'native_drift_rejected':rejected,'source_identity_sha256':run.sha(run.SOURCE_IDENTITY),
        'source_and_normal_binary_reused_unchanged':True,'active_arm_bound_bytes':list(run.ACTIVE),'remaining_forecasts':run.forecasts(),
        'runner_sha256':run.sha(run.HERE/'run.py'),'observer_only_root_change':run.read(run.SUITE/'observer/manifest.json')}
    result.update(accounting_gate_failure_releases_unspent_without_undo_charge=True,own_archive_roundtrip_and_historical_root_rejection=True,
                  archive_larger_than_single_target_envelope_retained=True)
    result.update(path_regression=test_paths.check(),shared_factory_used_by_actual_formal_pre_spawn=True,
                  physical_campaign_root=str(run.CAMPAIGN),shared_paths_sha256=run.sha(run.SUITE/'paths.py'),
                  shared_qdrant_path_and_parameter_tamper_rejected=True)
    run.save(run.HERE/'offline-readiness.json',result)
    print(json.dumps({'passed':True,'cases':len(cases),'configurations':['A','B'],'services_started':0}))
if __name__=='__main__':
    with (patch('subprocess.Popen',side_effect=AssertionError('offline Popen forbidden')),
          patch('socket.socket.bind',side_effect=AssertionError('offline port bind forbidden')),
          patch('socket.create_connection',side_effect=AssertionError('offline network forbidden'))):main()
