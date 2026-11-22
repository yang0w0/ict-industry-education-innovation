"""Exercise actual functional execute/native producers with no processes/HTTP.

All fake owner/charge, inventory, readiness and service replies are confined to
this test process. Real metadata, argv, runtime URL construction, shared output
quota, summary/drain consumers and actual NativeStack _spawn/_stop run.
"""
from pathlib import Path
from contextlib import contextmanager
import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('functional_bootstrap_fixture',HERE/'bootstrap.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)


def main():
    observed={'process_constructors':[],'HTTP_routes':[],'runtime_contracts':[],'stopped':[]}
    processes={};next_pid=700000;completed=0
    build_receipt=HERE/'builds/build-receipt.json'
    if not build_receipt.exists():raise FileNotFoundError('Final v2 build receipt required for the real prepare/verify path')
    source_hashes={str(p):b.sha(p) for p in (HERE/'bootstrap.py',HERE/'output_budget.py',HERE/'execute-approved.py',
                                           Path(__file__),b.BASE/'native_stack.py',b.PARSER/'function_lookup_test.go')}
    exec_spec=importlib.util.spec_from_file_location('functional_root_executor_fixture',HERE/'execute-approved.py')
    executor=importlib.util.module_from_spec(exec_spec);exec_spec.loader.exec_module(executor)
    with tempfile.TemporaryDirectory(prefix='consumer-fixture-',dir=HERE) as temporary:
        root=Path(temporary);b.PLAN=root/'fake-existing-plan.json';b.LIVE=root/'live'
        b.prepare(build_receipt)
        plan=b.verify()
        # Use real existing fixture receipts and limits module, without touching
        # the real action's preflight/activation directory.
        b.HERE=root
        shutil.copyfile(HERE/'output_budget.py',root/'output_budget.py')
        controller_pid=os.getpid();controller_time=b.psutil.Process(controller_pid).create_time()
        owner_pid=controller_pid;owner_time=controller_time
        owner={};ledger={'charged':53012,'events':[]};executor.HERE=root
        class FakeProcess:
            def __init__(self,pid=None):self.pid=os.getpid() if pid is None else pid
            def create_time(self):
                if self.pid==owner_pid:return owner_time
                if self.pid==controller_pid:return controller_time
                return processes[self.pid].created
            def memory_info(self):return SimpleNamespace(rss=1024**2)
            def cpu_times(self):return SimpleNamespace(user=.01,system=.01)
            def children(self,recursive=False):return []
            def is_running(self):return self.pid in processes and processes[self.pid].returncode is None
            def status(self):return 'running' if self.is_running() else b.psutil.STATUS_ZOMBIE
            def terminate(self):processes[self.pid].returncode=0
            def kill(self):processes[self.pid].returncode=-1
        class FakePopen:
            def __init__(self,argv,**kwargs):
                nonlocal next_pid,completed
                next_pid+=1;self.pid=next_pid;self.created=1000+self.pid
                self.returncode=None;self.stdout=io.BufferedReader(io.BytesIO(b'fixture-only stdout\n'))
                self.stderr=io.BufferedReader(io.BytesIO(b''));processes[self.pid]=self
                env=kwargs['env'];name=Path(argv[0]).name
                observed['process_constructors'].append({'pid':self.pid,'program':name,'argv':list(map(str,argv))})
                if name in {Path(row['path']).name for row in plan['builds'].values()}:
                    variant=env['C30_FUNCTION_VARIANT'];out=Path(env['C30_FUNCTION_OUTPUT'])
                    assert not out.exists() and out==b.LIVE/variant/'go'
                    runtime=json.loads(Path(env['C30_FUNCTION_RUNTIME']).read_text('utf-8'))
                    assert runtime['embedding_endpoint'].endswith('/v1/embeddings')
                    assert runtime['reranker_endpoint'].endswith('/rerank')
                    assert '/collections/' not in runtime['qdrant_address'] and runtime['qdrant_collection'].startswith('test_c30_function_'+variant+'_')
                    assert runtime['mock_endpoint'].endswith(':42005')
                    assert runtime['output_bounds']==b.GO_BOUNDS
                    assert '-test.run=^TestC30FunctionLookup$' in argv and '-test.timeout=650s' in argv
                    observed['runtime_contracts'].append({'variant':variant,**{k:v for k,v in runtime.items() if k!='mock_api_key'}})
                    out.mkdir()
                    summary={'complete':True,'first_failure':'','opportunity_occurrences':544,'actual_Mock_Do_calls':569,
                             'counts':{'prime_Do':4,'opportunity_HIT':0,'opportunity_MISS':544,'opportunity_UNKNOWN':0,
                                       'hard_negative_HIT':0,'hard_negative_MISS':21}}
                    (out/'summary.json').write_text(json.dumps(summary),'utf-8')
                    completed+=569;self.returncode=0
            def poll(self):return self.returncode
            def wait(self,timeout=None):self.returncode=0;return 0
            def terminate(self):self.returncode=0
            def kill(self):self.returncode=-1
        class FakeInventory:
            def __init__(self,*args,**kwargs):pass
            def collect(self):return {'gate_bytes':128*1024**2,'errors':[]}
        original_factory=b.native_stack
        def factory(plan,deadline,budget):
            Original=original_factory(plan,deadline,budget)
            class Fixture(Original):
                def _verify_assets(self):self._write(self.base/'asset-verification.json',{'fixture_only':True,'asset_rehash_stubbed':True})
                def _reserve(self,name):
                    self._ports[name]={'qdrant_http':42001,'qdrant_grpc':42002,'embedding':42003,'reranker':42004,'mock':42005,'gateway':42006}[name]
                    return self._ports[name]
                def _wait(self,record,url,timeout=120):observed['HTTP_routes'].append({'kind':'readiness_stub','url':url})
                def _request(self,url,body=None,api_key=None,timeout=15,method=None):
                    assert url.startswith('http://127.0.0.1:')
                    observed['HTTP_routes'].append({'kind':'actual_consumer_fake_reply','url':url,'method':method or ('POST' if body is not None else 'GET')})
                    if url.endswith('/v1/embeddings'):value={'data':[{'embedding':[.001]*512}]}
                    elif url.endswith('/admin/status'):value={'completed':completed,'failed':0,'rejected':0,'inflight':0,'waiting':0,'decoding_tokens':0}
                    elif '/collections/' in url:value={'result':{'points_count':0},'status':'ok'}
                    else:value={'status':'ok'}
                    return 200,{'Content-Type':'application/json'},json.dumps(value).encode()
                def _ctrl_break(self,pid):processes[pid].returncode=0;observed['stopped'].append(pid);return 0
            return Fixture
        original_load=b.load
        def loader(name,path):
            if name=='_functional_bounded_compaction_inventory':return SimpleNamespace(LiveInventory=FakeInventory)
            return original_load(name,path)
        original_read=b.read
        def reader(path):
            if Path(path)==b.BASE/'dispatch-owner.json':return dict(owner)
            return original_read(path)
        original_save=executor.save
        def saver(path,value):
            if Path(path)==b.BASE/'dispatch-owner.json':owner.clear();owner.update(value)
            else:original_save(path,value)
        @contextmanager
        def guard(scope):
            assert scope==b.SCOPE
            owner.update(state='active',pid=owner_pid,create_time=owner_time,phase=scope)
            try:yield
            finally:owner['state']='released'
        def event(**value):
            ledger['events'].append(value)
            if value['event']=='LOAD_CHARGED_BEFORE_ACTIVATION':
                assert value['charged_seconds']==1500 and not any(v['event']=='LOAD_CHARGED_BEFORE_ACTIVATION' for v in ledger['events'][:-1])
                ledger['charged']+=1500
                assert value['charged_total_seconds']==ledger['charged']
        original_spec=importlib.util.spec_from_file_location
        class ExistingActualBootstrap:
            def create_module(self,spec):return b
            def exec_module(self,module):assert module is b
        def spec_loader(name,path,*args,**kwargs):
            if name=='root_parser_function_bootstrap':
                return importlib.util.spec_from_loader(name,ExistingActualBootstrap(),origin=str(HERE/'bootstrap.py'))
            return original_spec(name,path,*args,**kwargs)
        original_text=Path.read_text
        def text_reader(path,*args,**kwargs):
            if Path(path)==b.BASE/'load-ledger.jsonl':
                return ''.join(json.dumps(v)+'\n' for v in ledger['events'])
            return original_text(path,*args,**kwargs)
        with patch.object(b,'native_stack',factory),patch.object(b,'load',loader),patch.object(b,'read',reader),\
             patch.object(executor,'read',reader),patch.object(executor,'save',saver),\
             patch.object(b.bench,'charged',lambda:ledger['charged']),patch.object(b.bench,'event',event),\
             patch.object(b.bench,'dispatch_guard',guard),patch.object(Path,'read_text',text_reader),\
             patch.object(importlib.util,'spec_from_file_location',spec_loader),\
             patch.object(b,'inventory',lambda roots:{'logical_bytes':128*1024**2,'allocated_bytes':128*1024**2,'errors':[]}),\
             patch.object(b.time,'sleep',lambda seconds:None),\
             patch.object(subprocess,'Popen',FakePopen),patch.object(b.psutil,'Process',FakeProcess),\
             patch.object(b.psutil,'process_iter',lambda attrs:[]),\
             patch.object(b.psutil,'virtual_memory',lambda:SimpleNamespace(available=24*1024**3)),\
             patch.object(b.psutil,'disk_usage',lambda root:SimpleNamespace(free=64*1024**3)),\
             patch.object(b.psutil,'cpu_percent',lambda *args,**kwargs:0):
            executor.main()
            result=b.read(b.LIVE/'result.json')
        assert result['state']=='complete_functional_pending_independent_request_analysis'
        assert len(result['variants'])==2 and [r['mock_delta'] for r in result['variants']]==[569,569]
        assert b.ACTIVE_BUDGET is None and all(p.returncode is not None for p in processes.values())
        assert len(observed['process_constructors'])==6 and len(observed['runtime_contracts'])==2
        assert owner['state']=='released' and ledger['charged']==54512
        assert [r['event'] for r in ledger['events']]==['LOAD_CHARGED_BEFORE_ACTIVATION','PHASE_CLOSED']
        assert b.read(root/'root-admission-01/stable-memory.json')['passed'] is True
        assert b.read(root/'root-admission-01/resource-admission.json')['admitted'] is True
        assert b.read(b.LIVE/'owned-closure.json')['all_stopped'] is True
        assert b.read(b.LIVE/'output-budget.json')['whole_new_encoded_limit_bytes']==64*1024**2
        assert source_hashes=={str(p):b.sha(p) for p in map(Path,source_hashes)}
        receipt={'schema':'functional_actual_execute_consumer_no_process_fixture_v1','passed':True,
                 'services_started':0,'HTTP_dispatched':0,'ledger_mutated':False,'actual_execute_and_native_spawn_stop_consumed':True,
                 'actual_root_executor_main_consumed':True,'actual_preflight_and_resource_formula_consumed':True,
                 'fake_ledger_events':ledger['events'],
                 'variant_runtime_contracts':observed['runtime_contracts'],'fake_processes':len(processes),
                 'all_fake_handles_closed':True,'one_whole_phase1500_contract_simulated':True,
                 'fixed_fields_verified':['embedding full route','reranker full route','qdrant base+collection','Mock base+backend model argv',
                                          'separate clean Go directory','Go bounds','two fixture argv','summary544+21+4','actual Do counters',
                                          'metadata/native/resource shared quota','finally cleanup and ACTIVE_BUDGET reset'],
                 'source_sha256':source_hashes,
                 'scope':'Consumer fixture only. All responses, authorizations, resources and process handles were fakes; no live correctness/readiness/performance claim.'}
        (HERE/'bootstrap-consumer-validation.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n','utf-8')
        print(json.dumps({'passed':True,'fake_processes':len(processes),'services_started':0,'HTTP_dispatched':0,'ledger_mutated':False}))


if __name__=='__main__':main()
