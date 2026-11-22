"""One preregistered Qdrant business/storage/readback acceptance; no retry."""
from pathlib import Path
import argparse, hashlib, importlib.util, json, os, re, subprocess, sys, threading, time, traceback, uuid
import psutil
from coverage_watch import Watch
from stop_control import StopControl, Cancelled

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
BASE=HERE.parent
PRIOR=BASE/'c32-online-execution-v5-20261106'
ORIGINAL=BASE/'c32-observation-contract2-20261106'
CONTRACT=ORIGINAL/'CONTRACT-FREEZE.json'
FROZEN_PLAN=ORIGINAL/'qdrant-plan.json'
FROZEN_PLAN_SHA='941ab6d8cfec3ef452ca78b4d8761ce6974e0cf0c60892302ced98d1ddbb5153'
OUT=HERE/'qdrant-check'
REPORT=HERE/'qdrant-report'
OWNER=BASE/'iv32/d01'
PLAN=HERE/'qdrant-plan.json'
SCOPE='execution_v5_Qdrant_dynamic_single_iv32_20261106'
FREEZE_SHA='9410d8b8e81fc10e1d2faee9521d7516654fd16fa306056b3ecef03c0070e6aa'
DATA_CAP=256*1024**2
REPORT_CAP=32*1024**2
TERMINAL_RESERVE=1024**2
RUNTIME_PYTHON=BASE.parent/'aiperf-mock-c200-60s-20261103-002925-0bb14c/venv/Scripts/python.exe'
RUNTIME_PYTHON_SHA='a1c74ce956ecc412b5a33a94bcca3fb295d0b7526718ed15348830aa4938174c'
FROZEN_FIELDS=('runtime','collection_name','collection_body','required_keyword_indexes','roots',
    'data_cap_bytes','report_cap_bytes','HTTP_evidence_cap_bytes','HTTP_request_body_cap_bytes',
    'HTTP_response_cap_bytes','epochs','points','upsert_chunks_per_epoch','points_per_chunk',
    'delete_ids_per_epoch','epoch_spacing_seconds','HTTP_setup_business','HTTP_mutation_business',
    'HTTP_final_business','HTTP_business_total','HTTP_health_total','HTTP_total','exact_final_count',
    'exact_count_request','collection_reported_points_count_is_approximate','full_roots_samples',
    'own_sampling_minimum_interval_seconds','collector_max_attempts','collector_common_seconds',
    'collector_history_cap_bytes','work_seconds','cleanup_seconds','outer_seconds','charge_seconds',
    'expected_charged_before','background_log_limit_per_stream_bytes','optimizer_evidence','coverage',
    'no_writer_or_RPC_retry','all_background_errors_fail_without_causal_exemption',
    'observations_cost_included','runtime_python','terminal_reserve_bytes_per_data_and_report',
    'terminal_receipt_cap_bytes','closed_manifest_cap_bytes','closed_manifest_files_cap')
sys.path.insert(0,str(BASE))
sys.path.append(str(PRIOR))
from evidence_binding import verify_latest_offline, verify_receipt
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ident(p):return dict(path=str(p),bytes=Path(p).stat().st_size,sha256=sha(p))
def require(ok,message):
    if not ok:raise RuntimeError(message)
def save(p,v):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
def terminal(p,v):
    raw=(json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode();require(len(raw)<=256*1024,'Terminal receipt byte cap')
    with Path(p).open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
def update(p,v):
    raw=(json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode()
    with Path(p).open('r+b') as f:f.write(raw);f.truncate();f.flush();os.fsync(f.fileno())

def persist_full_scan_failure(rt,error,index):
    """Persist actual collector failure before reducing it to a thread signal.

    Files are precreated before startup and share the original report cap.
    This is failure closure, never another business request or full-root scan.
    """
    require(index in (1,2),'Only the two fixed full-scan evidence slots are allowed')
    path=REPORT/f'full-scan-failure-{index}.json'
    receipt=REPORT/f'full-scan-failure-{index}.write.json'
    snapshot=getattr(error,'last_snapshot',None)
    state=dict(actual_exception_type=type(error).__name__,actual_exception_repr=repr(error),
        actual_reason=getattr(error,'reason',None),attempts=getattr(error,'attempts',None),
        last_snapshot_present=snapshot is not None,last_snapshot_serialized_bytes=None,
        last_snapshot_sha256=None,snapshot_saved=False,write_result='NOT_WRITTEN')
    def capacity(additional):
        left=rt.deadline.remaining(cleanup=True)
        stock=rt.scanner.inventory([REPORT],deadline=min(rt.deadline.end,time.monotonic()+min(2,left)))
        require(stock.get('errors')==[] and stock.get('complete') is True,'Failure report quota inventory incomplete')
        require(max(stock['logical_bytes'],stock['allocated_bytes'])+additional+TERMINAL_RESERVE<=REPORT_CAP,
                'Failure evidence exceeds unchanged report cap/reserve')
    try:
        require(path.is_file() and receipt.is_file() and path.stat().st_size==0 and receipt.stat().st_size==0,
                'Failure slots missing or already consumed')
        if snapshot is not None:
            raw_snapshot=(json.dumps(snapshot,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode('utf8')
            state.update(last_snapshot_serialized_bytes=len(raw_snapshot),last_snapshot_sha256=hashlib.sha256(raw_snapshot).hexdigest())
        payload=dict(schema='actual_diagnostic_full_inventory_failure_v1',**state,raw_last_snapshot=snapshot)
        raw=(json.dumps(payload,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode('utf8')
        require(len(raw)<=8*1024**2,'Full inventory failure evidence exceeds original8MiB per-record bound')
        capacity(len(raw)+65536)
        with path.open('r+b') as f:f.write(raw);f.truncate();f.flush();os.fsync(f.fileno())
        record=ident(path)
        require(record['bytes']==len(raw) and record['sha256']==hashlib.sha256(raw).hexdigest(),
                'Full inventory failure evidence write/readback mismatch')
        state.update(snapshot_saved=snapshot is not None,write_result='SUCCESS',record=record)
        encoded=(json.dumps(state,ensure_ascii=False,indent=2)+'\n').encode('utf8')
        require(len(encoded)<=16384,'Failure write-result cap')
        capacity(len(encoded)+65536)
        update(receipt,state)
        state['receipt']=ident(receipt)
    except BaseException as persistence_error:
        state.update(snapshot_saved=False,write_result='FAILED_STOP',persistence_exception=repr(persistence_error),
                     missing_snapshot_not_reconstructed=True)
        try:
            encoded=(json.dumps(state,ensure_ascii=False,indent=2)+'\n').encode('utf8')
            require(len(encoded)<=16384,'Failure write-result cap')
            capacity(len(encoded)+65536)
            update(receipt,state);state['failure_receipt']=ident(receipt)
        except BaseException as descriptor_error:state['failure_receipt_error']=repr(descriptor_error)
    return state
def load(name,p):
    spec=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
def collect_bounded(c,deadline,cleanup=False):
    left=deadline.remaining(cleanup=cleanup);require(left>2,'No inventory/receipt time remains');c.max_elapsed_seconds=min(45,left-2);value=c.collect();deadline.remaining(cleanup=cleanup);value['diagnostic_collect_max_seconds']=c.max_elapsed_seconds;return value
def binding_records(path):
    doc=read(path);require(doc['schema']=='inventory_v5_source_binding_contract2_v1','Unified v5 binding schema required')
    frozen=doc.get('contract_freeze_sha256') or doc.get('contract_freeze',{}).get('sha256');require(frozen==FREEZE_SHA,'Unified binding contract differs')
    rows=doc.get('artifacts',doc.get('source_artifacts',[]));require(len(rows)==12 and len({x['path'] for x in rows})==12,'Unified twelve-source binding required')
    for row in rows:require(ident(Path(row['path']))==row,'Bound v5 artifact changed')
    return rows
def contract():
    require(sha(CONTRACT)==FREEZE_SHA,'Observation contract freeze changed')
    freeze=read(CONTRACT)
    for row in freeze['artifacts']:require(ident(Path(row['path']))==row,'Frozen observation contract artifact changed')
    return freeze
def prepare(scanner,collector,binding):
    raise RuntimeError('OFFLINE_CONTROL_REVISION_ONLY: no service plan or activation is authorized')
    contract();offline=verify_latest_offline()
    require(Path(scanner).resolve()==(BASE/'storage_inventory_v5.py').resolve()
            and Path(collector).resolve()==(BASE/'live_inventory_retry_v5.py').resolve(),
            'Use exactly the accepted production v5 scanner and collector')
    require(Path(binding).resolve()==(HERE/'inventory-binding.json').resolve(),'Use the root unified inventory binding path');records=binding_records(binding)
    require(records==read(offline['collector_binding']['path'])['artifacts'],'Full accepted collector dependency binding differs')
    require({str(Path(scanner)),str(Path(collector))}.issubset({x['path'] for x in records}),'Diagnostic source not in unified binding')
    old=read(BASE/'c32-online-epochs-shortpath-20261106/qdrant-check/plan.json');roots=read(BASE/'c32-inventory-route-feasibility-20261106/space-stock.json')['roots']
    response=BASE/'c32-online-epochs-shortpath-20261106/qdrant-check/http/000013.response';info=json.loads(response.read_bytes())['result'];optimizer=info['config']['optimizer_config']
    require((optimizer['deleted_threshold'],optimizer['vacuum_min_vector_number'],optimizer['flush_interval_sec'])==(.2,1000,5),'Accepted optimizer evidence drift')
    inputs=[HERE/'evidence_binding.py',FROZEN_PLAN,Path(__file__),HERE/'coverage_watch.py',HERE/'QDRANT-PLAN.md',HERE/'QDRANT-REVISION-02.md',HERE/'QDRANT-EXECUTION-BINDING.md',CONTRACT,BASE/'c32-online-epochs-shortpath-20261106/qdrant-check/probe.py',BASE/'c32-online-epochs-shortpath-20261106/paths.py',HERE/'paths.py',BASE/'native_stack.py',Path(scanner),Path(collector),Path(binding),response,RUNTIME_PYTHON]
    p=dict(schema='single_contract2_Qdrant_business_storage_plan_v1',scope=SCOPE,contract_freeze_sha256=FREEZE_SHA,runtime=old['runtime'],collection_name='jm_c032_gateway_2d1a61000001',collection_body=old['collection_body'],required_keyword_indexes=old['required_keyword_indexes'],roots=[x['root'] for x in roots],scanner=ident(Path(scanner)),collector=ident(Path(collector)),binding=ident(Path(binding)),dependencies=[ident(p) for p in inputs],physical_owner=str(OWNER),data_roots=[str(OWNER),str(OUT)],report_root=str(REPORT),data_cap_bytes=DATA_CAP,report_cap_bytes=REPORT_CAP,HTTP_evidence_cap_bytes=64*1024**2,HTTP_request_body_cap_bytes=2*1024**2,HTTP_response_cap_bytes=262144,epochs=8,points=2048,upsert_chunks_per_epoch=8,points_per_chunk=256,delete_ids_per_epoch=1024,epoch_spacing_seconds=6,HTTP_setup_business=9,HTTP_mutation_business=80,HTTP_final_business=11,HTTP_business_total=100,HTTP_health_total=1,HTTP_total=101,exact_final_count=1024,exact_count_request=dict(method='POST',path='/collections/{collection}/points/count',body=dict(exact=True)),collection_reported_points_count_is_approximate=True,full_roots_samples=2,own_sampling_minimum_interval_seconds=1,collector_max_attempts=3,collector_common_seconds=45,collector_history_cap_bytes=8*1024**2,work_seconds=200,cleanup_seconds=40,outer_seconds=240,charge_seconds=250,expected_charged_before=64662,background_log_limit_per_stream_bytes=16*1024**2,optimizer_evidence=dict(response=ident(response),config=optimizer,meaning='2048 points and half delete create an opportunity for default vacuum; rotation is not guaranteed and parameters are unchanged.'),coverage=dict(interval_seconds=.025,max_rounds=8192,max_events=4096,max_bytes=8*1024**2,baseline_is_not_birth=True,minimum_file_creations=1,minimum_file_disappearances=1,minimum_same_path_file_replacements=1,minimum_direct_directory_rotations=1,direct_rotation='Same volume+FileID ordinary UUID to UUID.deleted, or segment_builder_ to segments/UUID. Old disappearance plus unrelated new UUID is insufficient.',missing_coverage='FAIL and stop; no additional points/operations/wait/restart/probe.'),no_writer_or_RPC_retry=True,all_background_errors_fail_without_causal_exemption=True,observations_cost_included=True,offline_fixtures='Outside diagnostic data cap but retained in the original complete inventory; never moved out of scope.')
    require(sha(RUNTIME_PYTHON)==RUNTIME_PYTHON_SHA,'Validated native Python environment changed');p['runtime_python']=ident(RUNTIME_PYTHON);p['terminal_reserve_bytes_per_data_and_report']=TERMINAL_RESERVE;p['terminal_receipt_cap_bytes']=256*1024;p['closed_manifest_cap_bytes']=8*1024**2;p['closed_manifest_files_cap']=8192
    p['offline_evidence']=offline
    p['original_frozen_plan']=ident(FROZEN_PLAN)
    require(sha(FROZEN_PLAN)==FROZEN_PLAN_SHA,'Original frozen Qdrant plan changed')
    frozen=read(FROZEN_PLAN)
    for key in FROZEN_FIELDS:require(p[key]==frozen[key],'Frozen diagnostic business/limits changed: '+key)
    require(len(p['roots'])==16 and len(set(p['roots']))==14,'Original complete scope changed');require(sha(p['runtime']['path'])==p['runtime']['sha256'],'Qdrant binary changed');save(PLAN,p)
    print(json.dumps(dict(prepared=True,plan=ident(PLAN),services_started=0,new_charge_seconds=0)))
def validate(admission_sha,readiness_sha):
    require(sha(HERE/'qdrant-admission.json')==admission_sha and sha(HERE/'qdrant-readiness.json')==readiness_sha,'Diagnostic receipt SHA changed')
    p=read(PLAN);a=read(HERE/'qdrant-admission.json');r=read(HERE/'qdrant-readiness.json');archive=read(HERE/'archive6/completion.json')
    contract();offline=verify_latest_offline()
    require(p.get('offline_evidence')==offline and r.get('offline_evidence')==offline,'Latest actual offline evidence binding changed')
    require(p.get('original_frozen_plan')==ident(FROZEN_PLAN) and sha(FROZEN_PLAN)==FROZEN_PLAN_SHA,'Original frozen Qdrant plan changed')
    frozen=read(FROZEN_PLAN)
    for key in FROZEN_FIELDS:require(p[key]==frozen[key],'Frozen diagnostic business/limits changed: '+key)
    records=binding_records(HERE/'inventory-binding.json')
    require(records==read(offline['collector_binding']['path'])['artifacts'],'Full accepted collector dependency binding differs')
    require(Path(p['scanner']['path']).resolve()==(BASE/'storage_inventory_v5.py').resolve()
            and Path(p['collector']['path']).resolve()==(BASE/'live_inventory_retry_v5.py').resolve(),
            'Use exactly the accepted production v5 scanner and collector')
    require(Path(sys.executable).resolve()==Path(p['runtime_python']['path']).resolve() and ident(Path(sys.executable))==p['runtime_python'],'Use the original frozen AIPerf venv Python; no new environment/dependencies')
    require(sha(CONTRACT)==FREEZE_SHA and p['contract_freeze_sha256']==FREEZE_SHA,'Frozen contract changed')
    require(a['admitted'] and a['scope']==p['scope']==SCOPE and a['plan_sha256']==sha(PLAN) and a['readiness_sha256']==readiness_sha,'Diagnostic not admitted')
    require(a['charged_before']==64662 and a['projected_bytes']==DATA_CAP+REPORT_CAP,'Diagnostic budget/storage projection drift')
    require(r['plan_sha256']==sha(PLAN),'Final diagnostic readiness plan differs')
    assembly=verify_receipt(r['assembly_receipt'],HERE/'assembly-result.json')
    require(assembly.get('passed') is True,'Actual no-service assembly checks must pass')
    require(archive['passed'] and archive['exact_file_count']==6 and archive['prior17_and_hash_manifests_unchanged'],'Exact-six archive completion required')
    require(a['archive_completion']==ident(HERE/'archive6/completion.json'),'Archive receipt binding differs')
    for row in p['dependencies']+r['artifacts']:require(ident(Path(row['path']))==row,'Diagnostic dependency changed')
    require(sha(p['runtime']['path'])==p['runtime']['sha256'],'Qdrant runtime changed');require(not OWNER.exists() and not OUT.exists() and not REPORT.exists(),'Single diagnostic already consumed')
    return p,a
def points(epoch,keys,start=1,count=256):
    values=[]
    for i in range(start,start+count):
        vector=[0.0]*512;vector[(i-1)%512]=1.0
        payload={k:f'contract2-e{epoch:02d}-p{i:04d}-k{n}-synthetic' for n,k in enumerate(keys)};payload['diagnostic_synthetic']=True
        values.append(dict(id=i,vector=vector,payload=payload))
    return values
def runtime_module():
    m=load('_contract2_old_Qdrant_lifecycle',BASE/'c32-online-epochs-shortpath-20261106/qdrant-check/probe.py');m.HERE=OUT;m.SCOPE=SCOPE;m.paths=load('_contract2_shared_physical_paths',HERE/'paths.py');require(m.paths.diagnostic_case()==OWNER,'Formal/diagnostic shared physical factory differs');return m
def make_runtime(m,p,deadline,factory,scanner):
    class Capture(m.Capture):
        def __init__(self,root):
            super().__init__(root)
            for n in range(1,102):
                for suffix in ('.request','.response','.json'):
                    with (self.root/f'{n:06d}{suffix}').open('xb') as f:f.flush();os.fsync(f.fileno())
        def record(self,method,url,body,status,headers,response,complete,error=None):
            require(self.count<101 and len(body)<=2*1024**2,'Fixed HTTP count/body cap exceeded');self.count+=1;self.nonhealth+=not url.endswith('/healthz');prefix=self.root/f'{self.count:06d}'
            meta=dict(method=method,url=url,request_sha256=hashlib.sha256(body).hexdigest(),request_bytes=len(body),status=status,response_sha256=hashlib.sha256(response).hexdigest(),response_bytes=len(response),response_headers=headers,response_complete=complete,error=error)
            encoded=m.rawjson(meta);self.total+=len(body)+len(response)+len(encoded);require(self.total<=64*1024**2,'64MiB HTTP evidence cap')
            for suffix,data in [('.request',body),('.response',response),('.json',encoded)]:
                with Path(str(prefix)+suffix).open('r+b') as f:f.write(data);f.truncate();f.flush();os.fsync(f.fileno())
    m.Capture=Capture
    class Runtime(m.Runtime):
        def rpc(self,*args,**kwargs):
            control=getattr(self,'control',None)
            if control is not None:control.check('HTTP_before_runtime_rpc')
            try:return super().rpc(*args,**kwargs)
            except BaseException as error:
                if control is not None:control.fail('HTTP_or_own_inventory',error)
                raise
        def owned_listeners(self):
            # Inherited rpc calls monitor first, which can block inside a collector.
            # Recheck after it and immediately before connection construction/request.
            control=getattr(self,'control',None)
            if control is not None:control.check('HTTP_after_monitor_before_listener_and_request')
            listeners=super().owned_listeners()
            if control is not None:control.check('HTTP_after_listener_before_request')
            return listeners
        def scope(self):return dict(storage_root=str(self.dep/'qdrant-storage'),collection=p['collection_name'],shard='0',temp_segments=True)
        def collector(self,roots,history,active=False):
            def scan(*args,**kwargs):
                control=getattr(self,'control',None)
                if control is not None:control.check('collector_before_underlying_scan')
                return scanner.inventory(*args,**kwargs)
            return factory(roots,history,allowed_retry_roots=[self.dep/'qdrant-storage'] if active else [],active_scope=self.scope() if active else None,scan=scan)
        def bind_scope(self):
            require((self.dep/'qdrant-storage/collections'/p['collection_name']/'0/segments').is_dir(),'Initialized collection scope missing')
            if not getattr(self,'active_bound',False):
                self.own.active_scope=self.scope();self.own.set_allowed_retry_roots([self.dep/'qdrant-storage']);self.active_bound=True
        def logs(self,final=False):
            if not hasattr(self,'log_state'):self.log_state={};self.log_errors=[]
            pattern=re.compile(rb'\bERROR\b|os error (?:5|32)\b|permission denied|access denied|sharing violation|sharing conflict|storage error|failed to (?:flush|write|read|save|open|create|rename|remove)',re.I)
            ansi=re.compile(rb'\x1b\[[0-?]*[ -/]*[@-~]')
            for name in ('stdout','stderr'):
                path=self.dep/f'qdrant-0.{name}.log'
                if not path.exists():
                    if final or self.records:
                        self.log_errors.append(dict(path=str(path),event='missing_required_stream',final=final))
                        raise RuntimeError('Required started/final background log missing: '+str(path))
                    continue
                state=self.log_state.setdefault(str(path),dict(offset=0,pending=b'',identity=None))
                with path.open('rb') as f:
                    st=os.fstat(f.fileno());key=(st.st_dev,st.st_ino)
                    if state['identity'] is not None:require(state['identity']==key,'Background log identity changed')
                    state['identity']=key;require(st.st_size>=state['offset'] and st.st_size<=16*1024**2,'Background log truncation/size cap')
                    f.seek(state['offset']);raw=f.read();state['offset']+=len(raw)
                data=state['pending']+raw;lines=data.split(b'\n');state['pending']=lines.pop()
                if final and state['pending']:lines.append(state['pending']);state['pending']=b''
                for line in lines:
                    line.decode('utf-8')
                    if pattern.search(ansi.sub(b'',line)):
                        self.log_errors.append(dict(path=str(path),line_sha256=hashlib.sha256(line).hexdigest(),line_bytes=len(line),preview=line[:1024].decode('utf-8')))
                        require(len(self.log_errors)<=64,'Background error evidence bound')
            require(not self.log_errors,'Qdrant background ERROR/permission/sharing/storage failure; no causal exemption')
        def monitor(self,force=False):
            control=getattr(self,'control',None)
            if control is not None:control.check('own_inventory_before_scan')
            self.deadline.remaining(cleanup=getattr(self,'cleanup_stage',False));now=time.monotonic()
            if not force and now-self.monitored<1:return
            if not hasattr(self,'own'):self.own=self.collector([self.owner,OUT,REPORT],OUT/'own-inventory.jsonl')
            storage=self.dep/'qdrant-storage';shard=storage/'collections'/p['collection_name']/'0'
            if not getattr(self,'active_bound',False) and (shard/'segments').is_dir() and (shard/'wal').is_dir():self.bind_scope()
            sample=collect_bounded(self.own,self.deadline,getattr(self,'cleanup_stage',False))
            if control is not None:control.check('own_inventory_after_scan_before_acceptance')
            self.monitored=time.monotonic();require(not sample['errors'] and sample['logical_bytes'] is not None,'Incomplete own observation')
            data=[row for row in sample['roots'] if Path(row['root'])!=REPORT];reports=[row for row in sample['roots'] if Path(row['root'])==REPORT]
            data_gate=max(sum(x['unique_logical_bytes'] for x in data),sum(x['unique_allocated_bytes'] for x in data));report_gate=max(sum(x['unique_logical_bytes'] for x in reports),sum(x['unique_allocated_bytes'] for x in reports))
            self.storage_peak=max(self.storage_peak,sample.get('conservative_guard_bytes',sample['gate_bytes']));self.data_peak=max(getattr(self,'data_peak',0),data_gate);self.report_peak=max(getattr(self,'report_peak',0),report_gate)
            require(data_gate+TERMINAL_RESERVE<=DATA_CAP and report_gate+TERMINAL_RESERVE<=REPORT_CAP and self.storage_peak+2*TERMINAL_RESERVE<=DATA_CAP+REPORT_CAP,'Fixed data/report caps including terminal reserve')
            memory=psutil.virtual_memory().available;disk=psutil.disk_usage(BASE.anchor).free;require(memory>=7*1024**3 and disk>=32*1024**3,'Original live memory/disk gate')
            m.append(OUT/'resource-samples.jsonl',dict(elapsed_seconds=self.deadline.elapsed(),data_gate_bytes=data_gate,report_gate_bytes=report_gate,sampled_conservative_guard_bytes=self.storage_peak,available_memory_bytes=memory,free_disk_bytes=disk));self.logs()
        def data_manifest(self,phase):
            require(self.process is None,'Closed manifest requires exact owned process exited');rows=[]
            def denied(error):raise error
            for folder,dirs,names in os.walk(self.owner,onerror=denied):
                for name in names:
                    self.deadline.remaining(cleanup=True);path=Path(folder)/name;st=path.stat();h=hashlib.sha256()
                    with path.open('rb') as f:
                        for block in iter(lambda:f.read(1024**2),b''):self.deadline.remaining(cleanup=True);h.update(block)
                    rows.append(dict(path=str(path),bytes=st.st_size,device=st.st_dev,inode=st.st_ino,links=st.st_nlink,mtime_ns=st.st_mtime_ns,sha256=h.hexdigest(),path_chars=len(str(path))));require(len(rows)<=8192,'Closed manifest file cap')
            value=dict(files=rows,data_retained=True,closed=True);raw=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode();require(len(raw)<=8*1024**2,'Closed manifest byte cap')
            with (REPORT/f'data-files-{phase}.json').open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
            control=getattr(self,'control',None)
            if control is None or not control.stop.is_set():self.monitor(True)
        def start(self,index):
            require(index==0 and not self.records,'Exactly one Qdrant start; no retry/restart');self.deadline.remaining();require(sha(p['runtime']['path'])==p['runtime']['sha256'],'Frozen binary changed')
            yaml=m.YAML(typ='safe');m.paths.verify_qdrant_config(yaml.load(self.config.read_text(encoding='utf-8')),self.owner,self.http,self.grpc)
            env=os.environ.copy()
            for key in list(env):
                if key.startswith(('QDRANT__','LLAMA_ARG_')):env.pop(key)
            temporary=self.dep/'process-temp/qdrant';temporary.mkdir(parents=True);env.update(GOMAXPROCS='4',RUN_MODE='development',MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='0',L3_ACCEPT_LLAMA_DEVICE='cpu',L3_ACCEPT_LLAMA_THREADS='4',TEMP=str(temporary),TMP=str(temporary),TMPDIR=str(temporary))
            for lease in self.leases:lease.close()
            self.leases=[];outputs=[]
            for name in ('stdout','stderr'):
                f=(self.dep/f'qdrant-0.{name}.log').open('xb');outputs.append(f);self.handles.append(f)
            import native_stack
            self.process=subprocess.Popen([p['runtime']['path'],'--config-path',str(self.config)],cwd=self.dep,env=env,stdin=subprocess.DEVNULL,stdout=outputs[0],stderr=outputs[1],**native_stack._hidden_console())
            self.record=dict(index=0,pid=self.process.pid,create_time=None,argv=[p['runtime']['path'],'--config-path',str(self.config)],stopped=False,descendants=[]);self.records.append(self.record);self.record['create_time']=psutil.Process(self.process.pid).create_time();save(OUT/'process-0.json',self.record)
            until=min(self.deadline.work_end,time.monotonic()+15)
            for _ in range(64):
                self.deadline.remaining(until=until)
                if {self.http,self.grpc}<=self.owned_listeners():break
                time.sleep(min(.25,self.deadline.remaining(until=until)))
            require({self.http,self.grpc}<=self.owned_listeners(),'Listener startup bound');status,_=self.rpc('GET','/healthz',health=True,until=until);require(status==200,'Single health request failed')
    rt=Runtime(p,deadline);rt.scanner=scanner;return rt
def procedure(rt,m,p):
    control=StopControl(rt.close,rt.deadline);rt.control=control
    try:
        return _procedure(rt,m,p,control)
    except BaseException as error:
        control.fail('main',error)
        raise control.first_exception or error
    finally:
        if not getattr(rt,'control_cleanup_done',False):control.finish()
        rt.control_result=control.snapshot()

def _procedure(rt,m,p,control):
    def checked(*args,**kwargs):
        control.check('HTTP_before_checked_rpc')
        try:
            value=m.checked_rpc(*args,**kwargs)
            control.check('HTTP_after_checked_rpc')
            return value
        except BaseException as error:
            control.fail('HTTP',error)
            raise
    control.check('before_start');rt.start(0);control.check('after_start');base='/collections/'+p['collection_name']
    require(checked(rt,'PUT',base,p['collection_body']) is True,'Collection create result')
    for key in p['required_keyword_indexes']:checked(rt,'PUT',base+'/index?wait=true',dict(field_name=key,field_schema='keyword'),True)
    rt.bind_scope();full=rt.collector(p['roots'],OUT/'full-inventory.jsonl',True);watch=Watch(rt.scanner,rt.dep/'qdrant-storage',p['collection_name'],rt.deadline,OUT/'coverage.jsonl',control=control);watch.thread.start();samples=[];errors=[];thread=None;intervals=[]
    def scan_twice():
        try:
            for index in range(2):
                control.check('full_scan_before_'+str(index+1))
                before=watch.result();started=rt.deadline.elapsed();result=collect_bounded(full,rt.deadline)
                control.check('full_scan_after_'+str(index+1)+'_before_acceptance')
                require(not result['errors'] and result['logical_bytes'] is not None,'Full scope incomplete');require(max(result['gate_bytes'],result.get('conservative_guard_bytes',0))<24*1024**3,'Original24GiB aggregate gate')
                after=watch.result();intervals.append(dict(index=index+1,start_seconds=started,end_seconds=rt.deadline.elapsed(),file_changes_during_scan=(after['file_creations']+after['file_disappearances'])-(before['file_creations']+before['file_disappearances']),direct_rotations_during_scan=after['direct_directory_rotations']-before['direct_directory_rotations'],natural_retry_triggered=result.get('retry_attempts',1)>1,retry_attempts=result.get('retry_attempts',1)))
                update(OUT/f'full-roots-{index+1}.json',result);samples.append(result)
        except Cancelled as exc:errors.append(dict(cancelled=True,error=repr(exc),attempted_scan=index+1))
        except BaseException as exc:
            if control.is_cancellation(exc):
                errors.append(dict(cancelled=True,error=repr(exc),reason=getattr(exc,'reason',None),attempts=getattr(exc,'attempts',None),attempted_scan=index+1))
                return
            control.fail('full_inventory',exc)  # Close starts BEFORE quota/persistence work or joins.
            try:
                proof=persist_full_scan_failure(rt,exc,index+1)
                if proof.get('write_result')!='SUCCESS':control.secondary('full_inventory_failure_persistence',RuntimeError(repr(proof)))
                errors.append(dict(error=repr(exc),failure_evidence=proof))
            except BaseException as persistence_error:
                control.secondary('full_inventory_failure_persistence',persistence_error)
                errors.append(dict(error=repr(exc),failure_evidence_error=repr(persistence_error)))
    try:
        begin=time.monotonic()
        for epoch in range(8):
            control.check('epoch');require(not watch.errors and not errors,'Background coverage/full collector failure');rt.deadline.remaining()
            for chunk in range(8):checked(rt,'PUT',base+'/points?wait=true',dict(points=points(epoch,p['required_keyword_indexes'],chunk*256+1,256)),True)
            payload={key:f'contract2-epoch{epoch:02d}-updated-k{n}-synthetic' for n,key in enumerate(p['required_keyword_indexes'])}
            checked(rt,'POST',base+'/points/payload?wait=true',dict(payload=payload,points=list(range(1,2049))),True);checked(rt,'POST',base+'/points/delete?wait=true',dict(points=list(range(1,1025))),True)
            if epoch==0:
                control.check('full_scan_worker_start');thread=threading.Thread(target=scan_twice,daemon=True);thread.start()
            target=begin+(epoch+1)*6
            while time.monotonic()<target:
                control.check('epoch_wait');rt.deadline.remaining();require(not watch.errors and not errors,'Background observer/scanner failure');rt.monitor();control.check('after_monitor');control.wait(min(.1,max(0,target-time.monotonic())))
        for chunk in range(8):
            ids=list(range(1025+chunk*128,1025+(chunk+1)*128));found=checked(rt,'POST',base+'/points',dict(ids=ids,with_payload=True,with_vector=False))
            require(len(found)==128 and {x['id'] for x in found}==set(ids),'Final payload readback IDs');require(all(x['payload'].get('diagnostic_synthetic') is True and all(x['payload'].get(k)==v for k,v in payload.items()) for x in found),'Final payload mismatch')
        ids=list(range(1025,1057));vectors=checked(rt,'POST',base+'/points',dict(ids=ids,with_payload=False,with_vector=True));expected={x['id']:x['vector'] for x in points(7,p['required_keyword_indexes'],1025,32)}
        require(len(vectors)==32 and {x['id'] for x in vectors}==set(ids) and all(x['vector']==expected[x['id']] for x in vectors),'Final vector readback mismatch')
        exact=checked(rt,'POST',base+'/points/count',dict(exact=True));require(type(exact.get('count')) is int and exact['count']==1024,'Final exact point count mismatch');rt.exact_point_count=exact['count']
        info=checked(rt,'GET',base);rt.collection_reported_point_count=info.get('points_count');require(set(info['payload_schema'])==set(p['required_keyword_indexes']),'Final collection/index schema');require(info['config']['params']['vectors']==p['collection_body']['vectors'],'Vector config drift');require(info['config']['optimizer_config']==p['optimizer_evidence']['config'],'Optimizer parameters changed');require(info.get('optimizer_status')=='ok' and info.get('status')=='green','Final optimizer/collection not healthy')
        while thread.is_alive():
            control.check('full_scan_completion_wait');thread.join(timeout=min(.1,rt.deadline.remaining()))
        control.check('after_full_scan_completion');require(not errors and len(samples)==2,'Two complete full-scope samples required')
    except BaseException as error:
        control.fail('main',error)
        raise
    finally:
        watch.stop.set()
        control.finish((('coverage_join',watch.thread),('full_inventory_join',thread)))
        rt.control_cleanup_done=True
        alive=thread.is_alive() if thread else False
        for path,value in [(OUT/'coverage-result.json',watch.result()),(OUT/'scanner-result.json',dict(completed_full_scans=len(samples),errors=errors,thread_alive=alive,intervals=intervals,natural_retry_covered=any(x['natural_retry_triggered'] for x in intervals),natural_retry_note='Actual turnover alone does not prove natural retry-path coverage.',stop_control=control.snapshot()))]:
            try:save(path,value)
            except BaseException as error:control.secondary('control_evidence_persistence',error)
        if control.first_exception is not None:raise control.first_exception
        require(not alive and not control.secondary_errors,'Diagnostic observer/process cleanup failed')
    cov=watch.result();require(not cov['errors'] and cov['file_creations']>0 and cov['file_disappearances']>0 and cov['same_path_file_replacements']>0 and cov['direct_directory_rotations']>0,'INSUFFICIENT_REAL_LIFECYCLE_COVERAGE')
    require(any(x['file_changes_during_scan']>0 for x in intervals),'INSUFFICIENT_FULL_SCAN_DYNAMIC_OVERLAP');require(rt.capture.count==101 and rt.capture.nonhealth==100,'Fixed101HTTP count mismatch');rt.logs()
def execute(admission_sha,readiness_sha):
    raise RuntimeError('OFFLINE_CONTROL_REVISION_ONLY: prior diagnostic consumed; no service or ledger activation')
    p,a=validate(admission_sha,readiness_sha);sys.path.insert(0,str(Path(p['collector']['path']).parent));scanner=load('_contract2_runtime_scanner',p['scanner']['path']);factory=load('_contract2_runtime_collector',p['collector']['path']).LiveInventory;m=runtime_module();import bench
    rt=None;deadline=None;rid=None;result=dict(passed=False,scope=SCOPE,state='preparing',contract_freeze_sha256=FREEZE_SHA)
    with bench.dispatch_guard(SCOPE):
        try:
            validate(admission_sha,readiness_sha);require(bench.charged()==64662,'Ledger changed before diagnostic');require(86400-64662-14640-1000-5200>=250,'Preserved future budget hold unavailable');require(psutil.virtual_memory().available>=8*1024**3 and psutil.disk_usage(BASE.anchor).free>=32*1024**3+DATA_CAP+REPORT_CAP,'Precharge memory/disk gate')
            OUT.mkdir();REPORT.mkdir();deadline=m.Deadline()
            for name in ('coverage.jsonl','events.jsonl','resource-samples.jsonl','full-roots-1.json','full-roots-2.json'):
                with (OUT/name).open('xb') as f:f.flush();os.fsync(f.fileno())
            for index in (1,2):
                for suffix in ('.json','.write.json'):
                    with (REPORT/f'full-scan-failure-{index}{suffix}').open('xb') as f:f.flush();os.fsync(f.fileno())
            rt=make_runtime(m,p,deadline,factory,scanner);rt.monitor(True);rid=uuid.uuid4().hex
            bench.event(event='GROUP_RESERVED',phase=SCOPE,path=str(OWNER),reservation_id=rid,reserved_seconds=250,charged_total_seconds=64662,rule='Separate single Qdrant business/storage diagnostic reservation; no activation yet')
            bench.event(event='LOAD_CHARGED_BEFORE_ACTIVATION',phase=SCOPE,path=str(OWNER),reservation_id=rid,arm='QDRANT_CONTRACT2',charged_seconds=250,charged_total_seconds=64912,rule='One fixed101HTTP procedure; shared200work+40cleanup+10accounting; no retries/failure refund')
            with (BASE/'load-ledger.jsonl').open('ab') as f:f.flush();os.fsync(f.fileno())
            save(OUT/'activation.json',dict(pid=os.getpid(),create_time=psutil.Process().create_time(),plan=ident(PLAN),admission_sha256=admission_sha,reservation_id=rid,charged_seconds=250));procedure(rt,m,p);result.update(passed=True,state='complete')
        except BaseException as exc:result.update(passed=False,state='failed',failure=repr(exc),traceback=traceback.format_exc())
        finally:
            if rt is not None:
                rt.cleanup_stage=True;cleanup_errors=[]
                for label,action in [('process_close',rt.close),('final_logs',lambda:rt.logs(True)),('closed_manifest',lambda:rt.data_manifest('closed')),('terminal_resources',lambda:rt.monitor(True))]:
                    try:action()
                    except BaseException as exc:cleanup_errors.append(dict(stage=label,error=repr(exc)))
                if cleanup_errors:result.update(passed=False,state='failed',cleanup_errors=cleanup_errors)
            actual=bench.charged()-64662;require(actual in (0,250),'Unexpected diagnostic charge delta')
            rows=[json.loads(line) for line in (BASE/'load-ledger.jsonl').read_text().splitlines() if line.strip()]
            if actual:bench.event(event='PHASE_CLOSED',phase=SCOPE,path=str(OWNER),state=result['state'],failure=result.get('failure'))
            if rid and any(x.get('event')=='GROUP_RESERVED' and x.get('reservation_id')==rid for x in rows):bench.event(event='GROUP_RESERVATION_CLOSED',phase=SCOPE,path=str(OWNER),reservation_id=rid,released_reserved_seconds=250-actual,charged_total_seconds=bench.charged(),state=result['state'],rule='Release only unspent paper reservation; spent diagnostic failures remain charged')
            if deadline is not None:
                result['wall_seconds_before_terminal_receipt']=deadline.elapsed()
                if deadline.elapsed()>=240:result.update(passed=False,state='failed',outer_deadline_exceeded=True)
            result.update(new_charge_seconds=actual,charged_total_seconds=bench.charged(),remaining_reserved_seconds=0,data_retained=True,physical_owner=str(OWNER))
            if rt is not None:result.update(processes=rt.records,HTTP_calls=rt.capture.count,HTTP_business_calls=rt.capture.nonhealth,HTTP_capture_bytes=rt.capture.total,exact_point_count=getattr(rt,'exact_point_count',None),collection_reported_point_count=getattr(rt,'collection_reported_point_count',None),collection_reported_point_count_is_approximate=True,sampled_data_peak_bytes=getattr(rt,'data_peak',None),sampled_report_peak_bytes=getattr(rt,'report_peak',None),background_log_errors=getattr(rt,'log_errors',[]))
            terminal(OUT/'result.json',result)
            if rt is not None:
                required_logs=[rt.dep/f'qdrant-0.{name}.log' for name in ('stdout','stderr')]
                ordinary_logs=[path for path in required_logs if path.exists() and not path.lstat().st_file_attributes&1024 and path.is_file()]
                streams_complete=len(ordinary_logs)==2
                terminal(REPORT/'log-audit.json',dict(passed=streams_complete and not getattr(rt,'log_errors',[]),
                    errors=getattr(rt,'log_errors',[]),sources=[ident(path) for path in ordinary_logs],
                    required_streams_present=streams_complete,all_raw_logs_preserved=streams_complete))
            with (BASE/'load-ledger.jsonl').open('ab') as f:f.flush();os.fsync(f.fileno())
    print(json.dumps(result,ensure_ascii=False));return 0 if result['passed'] else 2
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['prepare','execute']);ap.add_argument('--scanner-path',default=str(BASE/'storage_inventory_v5.py'));ap.add_argument('--collector-path',default=str(BASE/'live_inventory_retry_v5.py'));ap.add_argument('--binding-path',default=str(HERE/'inventory-binding.json'));ap.add_argument('--admission-sha256');ap.add_argument('--readiness-sha256');args=ap.parse_args()
    if args.action=='prepare':prepare(args.scanner_path,args.collector_path,args.binding_path)
    else:raise SystemExit(execute(args.admission_sha256,args.readiness_sha256))
