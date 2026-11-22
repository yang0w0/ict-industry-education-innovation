"""One charged Qdrant-only acceptance. Import/fixtures never start anything."""
from __future__ import annotations
from pathlib import Path
from datetime import datetime, timezone
import argparse, hashlib, http.client, importlib.util, json, math, os, signal, socket, subprocess, sys, time, traceback, uuid
import psutil
from ruamel.yaml import YAML

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
SUITE=HERE.parent
ROOT=SUITE.parent
sys.path.insert(0,str(ROOT))
spec=importlib.util.spec_from_file_location('_qdrant_short_shared_paths',SUITE/'paths.py')
paths=importlib.util.module_from_spec(spec);spec.loader.exec_module(paths)
from storage_inventory import inventory
PLAN=HERE/'plan.json'
SCOPE='qdrant_shortpath_same_binary_collection8_restart1_v1'
GIB=1024**3

def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def rawjson(x):return json.dumps(x).encode('utf-8')
def utc():return datetime.now(timezone.utc).isoformat()
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def write_new(p,value):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
def append(p,value):
    with Path(p).open('a',encoding='utf-8') as f:f.write(json.dumps(value,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
def no_reparse(p):
    for q in (Path(p),*Path(p).parents):
        if q.exists():require(not(getattr(q.stat(follow_symlinks=False),'st_file_attributes',0)&1024),'Reparse path refused')

class Deadline:
    def __init__(self,clock=time.monotonic):self.clock=clock;self.begin=clock();self.work_end=self.begin+200;self.end=self.begin+240
    def remaining(self,cleanup=False,until=None):
        left=min(self.end if cleanup else self.work_end,until if until is not None else math.inf)-self.clock()
        if left<=0:raise TimeoutError('Shared diagnostic deadline exhausted')
        return left
    def elapsed(self):return self.clock()-self.begin

def points():
    out=[]
    for i in range(1,9):
        vector=[0.0]*512;vector[i-1]=1.0
        payload={'entry_kind':'routecache_semantic','tenant_scope':'diag-tenant-a' if i<=4 else 'diag-tenant-b','model_scope':'diag-model','revision_scope':'diag-r1','knowledge_scope':'diag-k1','constraint_scope':'diag-c1','extra_scope':'diag-e1','prompt_scope':'diag-p1','diag_point':i}
        out.append({'id':i,'vector':vector,'payload':payload})
    return out

def checked_rpc(rt,method,path,body=None,completed=False):
    status,value=rt.rpc(method,path,body)
    require(status==200,'Qdrant non-health HTTP failure: '+str(status))
    if path=='/':require(value.get('version')=='1.15.1','Actual Qdrant version drift');return value
    require(value.get('status')=='ok','Qdrant response status not ok')
    if completed:require(value.get('result',{}).get('status')=='completed','wait=true operation did not complete')
    return value['result']

def verify_data(rt,plan,phase):
    base='/collections/'+plan['collection_name'];expected={p['id']:p for p in points()}
    info=checked_rpc(rt,'GET',base)
    require(info['points_count']==8,'Point count mismatch')
    require(info['config']['params']['vectors']==plan['collection_body']['vectors'],'Vector parameters drift')
    require(info['config']['optimizer_config']['default_segment_number']==1 and info['config']['wal_config']['wal_capacity_mb']==1,'Collection original parameters drift')
    require(set(info['payload_schema'])==set(plan['required_keyword_indexes']),'Required index set mismatch')
    require(all(info['payload_schema'][k]['data_type']=='keyword' for k in plan['required_keyword_indexes']),'Index type mismatch')
    fetched=checked_rpc(rt,'POST',base+'/points',{'ids':list(expected),'with_payload':True,'with_vector':True})
    require(len(fetched)==8 and {x['id'] for x in fetched}==set(expected),'Retrieve identity/count mismatch')
    for p in fetched:
        require(p['payload']==expected[p['id']]['payload'] and p['vector']==expected[p['id']]['vector'],'Retrieved vector/payload mismatch')
    scroll=checked_rpc(rt,'POST',base+'/points/scroll',{'limit':16,'with_payload':True,'with_vector':False,'filter':plan['filter']})
    require({x['id'] for x in scroll['points']}=={1,2,3,4} and scroll.get('next_page_offset') is None,'Filter/scroll mismatch')
    search=checked_rpc(rt,'POST',base+'/points/search',{'vector':expected[1]['vector'],'limit':1,'with_payload':True,'filter':plan['filter']})
    require(len(search)==1 and search[0]['id']==1 and search[0]['score']==1.0,'Cosine unit-basis search mismatch')
    rt.note('DATA_VERIFIED',phase=phase,points=8,indexes=plan['required_keyword_indexes'])

def fixed_procedure(rt,plan):
    """Exactly two starts; no retry of create/index/upsert/read/search."""
    try:
        rt.start(0);checked_rpc(rt,'GET','/')
        base='/collections/'+plan['collection_name']
        require(checked_rpc(rt,'PUT',base,plan['collection_body']) is True,'Collection create result not true')
        for key in plan['required_keyword_indexes']:
            checked_rpc(rt,'PUT',base+'/index?wait=true',{'field_name':key,'field_schema':'keyword'},True)
        checked_rpc(rt,'PUT',base+'/points?wait=true',{'points':points()},True)
        verify_data(rt,plan,'before_restart')
        rt.stop('fixed_restart');rt.data_manifest('before_restart')
        rt.start(1);checked_rpc(rt,'GET','/');verify_data(rt,plan,'after_restart')
    finally:
        rt.stop('terminal_cleanup')
    rt.data_manifest('after_restart')

class Capture:
    def __init__(self,root):self.root=Path(root);self.root.mkdir();self.count=0;self.nonhealth=0;self.total=0
    def record(self,method,url,body,status,headers,response,complete,error=None):
        self.count+=1;prefix=self.root/f'{self.count:06d}'
        if not url.endswith('/healthz'):self.nonhealth+=1
        meta={'method':method,'url':url,'request_sha256':hashlib.sha256(body).hexdigest(),'request_bytes':len(body),'status':status,'response_headers':headers,'response_sha256':hashlib.sha256(response).hexdigest(),'response_bytes':len(response),'response_complete':complete,'error':error,'at_utc':utc()}
        encoded=rawjson(meta)
        require(self.total+len(body)+len(response)+len(encoded)<=4194304,'Total HTTP evidence cap exceeded')
        for suffix,data in [('.request',body),('.response',response)]:
            with Path(str(prefix)+suffix).open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        write_new(Path(str(prefix)+'.json'),meta);self.total+=len(body)+len(response)+len(encoded)

class Runtime:
    def __init__(self,plan,deadline):
        self.plan=plan;self.deadline=deadline;self.owner=paths.diagnostic_case();self.dep=paths.stack_base(self.owner)/'dependencies';self.process=None;self.record=None;self.records=[];self.handles=[];self.leases=[];self.monitored=-1e20;self.storage_peak=0
        try:self.prepare()
        except BaseException:
            self.close();raise
    def prepare(self):
        require(not self.owner.exists(),'One diagnostic owner already exists; no reuse')
        no_reparse(self.owner);self.dep.mkdir(parents=True)
        for value in paths.qdrant_paths(self.owner).values():Path(value).mkdir()
        for _ in range(2):
            sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM);self.leases.append(sock);sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1);sock.bind(('127.0.0.1',0))
        self.http,self.grpc=[s.getsockname()[1] for s in self.leases]
        yaml=YAML(typ='safe');self.config=self.dep/'qdrant.yaml'
        paths.write_qdrant_config(yaml,self.config,self.owner,self.http,self.grpc)
        paths.verify_qdrant_config(yaml.load(self.config.read_text(encoding='utf-8')),self.owner,self.http,self.grpc)
        self.capture=Capture(HERE/'http')
        write_new(HERE/'effective-config.json',{'config':paths.qdrant_config(self.owner,self.http,self.grpc),'path':str(self.config),'sha256':sha(self.config),'owner':str(self.owner),'formal_storage_chars':len(paths.qdrant_paths(paths.formal_arm(1))['storage_path']),'actual_storage_chars':len(paths.qdrant_paths(self.owner)['storage_path'])})
    def note(self,event,**values):append(HERE/'events.jsonl',{'event':event,'at_utc':utc(),'elapsed_seconds':self.deadline.elapsed(),**values})
    def monitor(self,force=False):
        self.deadline.remaining(cleanup=True)
        now=time.monotonic()
        if not force and now-self.monitored<1:return
        stock=inventory([self.owner,HERE]);self.monitored=now
        require(not stock['errors'],'Owned storage measurement incomplete')
        self.storage_peak=max(self.storage_peak,stock['gate_bytes'])
        sample={'elapsed_seconds':self.deadline.elapsed(),'owned_logical_bytes':stock['logical_bytes'],'owned_allocated_bytes':stock['allocated_bytes'],'owned_gate_bytes':stock['gate_bytes'],'available_memory_bytes':psutil.virtual_memory().available,'free_disk_bytes':psutil.disk_usage(ROOT.anchor).free}
        append(HERE/'resource-samples.jsonl',sample)
        require(stock['gate_bytes']<=134217728,'Fixed128MiB diagnostic storage limit exceeded')
        require(sample['available_memory_bytes']>=7*GIB and sample['free_disk_bytes']>=32*GIB,'Inherited live memory/disk floor')
    def own_process(self):
        require(self.process is not None and self.process.poll() is None,'Owned Qdrant exited before readiness')
        p=psutil.Process(self.record['pid']);require(abs(p.create_time()-self.record['create_time'])<.001,'PID creation identity changed')
        return p
    def owned_listeners(self):
        return {c.laddr.port for c in self.own_process().net_connections(kind='tcp') if c.status==psutil.CONN_LISTEN and c.laddr.ip=='127.0.0.1'}
    def rpc(self,method,path,body=None,health=False,until=None):
        self.monitor();remaining=self.deadline.remaining(until=until);payload=b'' if body is None else rawjson(body)
        require(self.http in self.owned_listeners(),'HTTP listener is not owned by the current exact Qdrant process')
        timeout=min(2 if health else 5,remaining);url=f'http://127.0.0.1:{self.http}'+path
        conn=http.client.HTTPConnection('127.0.0.1',self.http,timeout=timeout);status=None;headers={};raw=bytearray();complete=False;error=None
        try:
            conn.request(method,path,body=payload,headers={'Content-Type':'application/json','Connection':'close'})
            response=conn.getresponse();status=response.status;headers=dict(response.getheaders())
            while True:
                self.deadline.remaining(until=until)
                if conn.sock is not None:conn.sock.settimeout(min(timeout,self.deadline.remaining(until=until)))
                block=response.read1(min(16384,262145-len(raw)))
                if not block:complete=True;break
                raw.extend(block);require(len(raw)<=262144,'Response capture cap exceeded')
            self.deadline.remaining(until=until)
        except BaseException as exc:error=repr(exc);raise
        finally:
            conn.close();self.capture.record(method,url,payload,status,headers,bytes(raw),complete,error)
        self.monitor()
        if health:return status,bytes(raw)
        require(complete,'Incomplete response')
        return status,json.loads(raw)
    def start(self,index):
        self.deadline.remaining();require(index==len(self.records) and index in (0,1),'Exactly one fixed restart')
        require(self.process is None,'Previous owned process not closed')
        require(sha(self.plan['runtime']['path'])==self.plan['runtime']['sha256'],'Frozen Qdrant changed')
        yaml=YAML(typ='safe');paths.verify_qdrant_config(yaml.load(self.config.read_text(encoding='utf-8')),self.owner,self.http,self.grpc)
        env=os.environ.copy()
        for key in list(env):
            if key.startswith('QDRANT__') or key.startswith('LLAMA_ARG_'):env.pop(key)
        temp=self.dep/'process-temp'/'qdrant';temp.mkdir(parents=True,exist_ok=True)
        env.update(GOMAXPROCS='4',RUN_MODE='development',MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='0',L3_ACCEPT_LLAMA_DEVICE='cpu',L3_ACCEPT_LLAMA_THREADS='4',TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp))
        for sock in self.leases:sock.close()
        self.leases=[]
        outputs=[]
        for name in ('stdout','stderr'):
            handle=(self.dep/f'qdrant-{index}.{name}.log').open('xb');outputs.append(handle);self.handles.append(handle)
        import native_stack
        self.process=subprocess.Popen([self.plan['runtime']['path'],'--config-path',str(self.config)],cwd=self.dep,env=env,stdin=subprocess.DEVNULL,stdout=outputs[0],stderr=outputs[1],**native_stack._hidden_console())
        self.record={'index':index,'pid':self.process.pid,'create_time':None,'argv':[self.plan['runtime']['path'],'--config-path',str(self.config)],'stopped':False,'descendants':[]};self.records.append(self.record)
        self.record['create_time']=psutil.Process(self.process.pid).create_time()
        write_new(HERE/f'process-{index}.json',self.record);self.note('QDRANT_STARTED',**self.record)
        until=min(self.deadline.work_end,time.monotonic()+(45 if index==0 else 40))
        for attempt in range(64):
            self.monitor();self.deadline.remaining(until=until)
            if {self.http,self.grpc}<=self.owned_listeners():
                try:
                    status,_=self.rpc('GET','/healthz',health=True,until=until)
                    if status==200:self.note('QDRANT_READY',index=index,attempt=attempt+1);return
                except (OSError,TimeoutError,http.client.HTTPException) as exc:self.note('HEALTH_POLL_FAILURE',index=index,attempt=attempt+1,error=repr(exc))
            time.sleep(min(.5,self.deadline.remaining(until=until)))
        raise TimeoutError('Fixed health attempt bound exhausted')
    def stop(self,reason):
        if self.process is None:return
        process=self.process;record=self.record;forced=False;children=[]
        try:
            if process.poll() is None:
                if record['create_time'] is None:
                    # The original Popen handle remains authoritative even if
                    # initial PID metadata retrieval failed; no PID-only kill.
                    process.kill();forced=True;process.wait(timeout=min(5,self.deadline.remaining(cleanup=True)))
                    raise RuntimeError('Initial process identity unavailable; exact Popen handle killed')
                p=self.own_process();children=[{'pid':c.pid,'create_time':c.create_time()} for c in p.children(recursive=True)];record['descendants']=children
                import native_stack
                self.deadline.remaining(cleanup=True)
                record['ctrl_break_helper_exit']=native_stack.NativeStack._ctrl_break(None,process.pid)
                try:process.wait(timeout=min(10,self.deadline.remaining(cleanup=True)))
                except subprocess.TimeoutExpired:
                    if process.poll() is None:self.own_process();process.kill();forced=True
                    process.wait(timeout=min(5,self.deadline.remaining(cleanup=True)))
            for child in children:
                try:
                    c=psutil.Process(child['pid']);same=abs(c.create_time()-child['create_time'])<.001
                    child['state']='original_still_alive' if same and c.is_running() else 'original_exited_or_pid_reused'
                except psutil.NoSuchProcess:child['state']='original_exited'
            record.update(stopped=process.poll() is not None,exit_code=process.poll(),forced=forced,close_reason=reason)
            require(record['stopped'] and all(c['state']!='original_still_alive' for c in children),'Owned Qdrant/descendant close not confirmed')
            require(not forced,'Forced process termination invalidates acceptance')
        finally:
            record.update(stopped=process.poll() is not None,exit_code=process.poll(),forced=forced,close_reason=reason)
            write_new(HERE/f'process-{record["index"]}-close-{uuid.uuid4().hex}.json',record)
            for f in self.handles:f.close()
            self.handles=[]
            if record['stopped']:self.process=None
            self.note('QDRANT_CLOSE',**record)
    def data_manifest(self,phase):
        self.deadline.remaining(cleanup=True);require(self.process is None,'Data manifest requires owned process closed')
        rows=[]
        for folder,dirs,names in os.walk(self.owner):
            for name in names:
                self.deadline.remaining(cleanup=True);p=Path(folder)/name;st=p.stat();rows.append({'path':str(p),'bytes':st.st_size,'device':st.st_dev,'inode':st.st_ino,'links':st.st_nlink,'mtime_ns':st.st_mtime_ns,'sha256':sha(p),'path_chars':len(str(p))})
        write_new(HERE/f'data-files-{phase}.json',{'files':rows,'maximum_actual_path_chars':max((x['path_chars'] for x in rows),default=0),'data_retained':True})
        self.monitor(True)
    def close(self):
        for sock in self.leases:sock.close()
        self.leases=[]
        if self.process is not None:self.stop('outer_finally')
        for handle in self.handles:handle.close()
        self.handles=[]

def charge_once(bank,expected,state,sync=lambda:None):
    require(bank.charged()==expected,'Current ledger differs from admission')
    rid=uuid.uuid4().hex;state['reservation_id']=rid
    state['reserve_attempted']=True
    bank.event(event='GROUP_RESERVED',phase=SCOPE,path=str(paths.diagnostic_case()),reservation_id=rid,reserved_seconds=250,charged_total_seconds=expected,rule='separate finite Qdrant functional procedure reservation; no activation yet');sync()
    bank.event(event='LOAD_CHARGED_BEFORE_ACTIVATION',phase=SCOPE,path=str(paths.diagnostic_case()),arm='QDRANT_FUNCTIONAL',charged_seconds=250,charged_total_seconds=expected+250,rule='one Qdrant-only8point/8index procedure including exactly one restart; shared200work+40cleanup outer240+10charge250; failure retained');sync()
    return rid

def validate_ready(admission_sha):
    require(sha(HERE/'admission.json')==admission_sha,'Admission receipt changed')
    admission=read(HERE/'admission.json');plan=read(PLAN);ready=read(HERE/'readiness.json')
    require(admission['admitted'] and admission['scope']==SCOPE and admission['plan_sha256']==sha(PLAN) and admission['readiness_sha256']==sha(HERE/'readiness.json'),'Admitted scope/readiness mismatch')
    require(admission['charged_before']==62862 and admission['projected_bytes']==134217728 and admission['required_ABBA_budget_hold_seconds']==5200,'Admitted budget/storage boundaries drift')
    require(ready['passed'] and ready['plan_sha256']==sha(PLAN),'Readiness failed or plan drift')
    for item in [*plan['input_bindings'],plan['runtime'],*ready['artifacts']]:require(sha(item['path'])==item['sha256'],'Frozen diagnostic input changed: '+item['path'])
    require(plan['scope']==SCOPE and plan['timing_and_billing']['charge_seconds']==250,'Fixed procedure drift')
    require(not (HERE/'activation.json').exists() and not (HERE/'result.json').exists(),'One diagnostic is already consumed; no repeat')
    return plan,admission

def execute(admission_sha):
    plan,admission=validate_ready(admission_sha)
    import bench
    rt=None;charged=False;rid=None;deadline=None;billing={}
    result={'passed':False,'scope':SCOPE,'state':'preparing','performance':'NOT_RUN','new_charge_seconds':0,'requests_expected_nonhealth':20}
    with bench.dispatch_guard(SCOPE):
        try:
            validate_ready(admission_sha);require(bench.charged()==admission['charged_before'],'Ledger changed under dispatch lock')
            require(86400-bench.charged()-14640-1000-5200>=250,'Required future ABBA hold not available')
            require(psutil.virtual_memory().available>=7*GIB and psutil.disk_usage(ROOT.anchor).free>=32*GIB,'Precharge memory/disk floor')
            deadline=Deadline();rt=Runtime(plan,deadline);rt.monitor(True)
            def sync():
                with (ROOT/'load-ledger.jsonl').open('ab') as f:f.flush();os.fsync(f.fileno())
            rid=charge_once(bench,admission['charged_before'],billing,sync);charged=True
            write_new(HERE/'activation.json',{'at_utc':utc(),'pid':os.getpid(),'create_time':psutil.Process().create_time(),'plan_sha256':sha(PLAN),'admission_sha256':admission_sha,'reservation_id':rid,'charged_seconds':250})
            fixed_procedure(rt,plan);deadline.remaining(cleanup=True)
            require(rt.capture.nonhealth==20,'Fixed non-health request count drift')
            result.update(passed=True,state='complete')
        except BaseException as exc:result.update(state='failed',failure=repr(exc),traceback=traceback.format_exc())
        finally:
            # Under the same dispatch lock, ledger totals decide even if an
            # append succeeded and its following fsync raised.
            actual_charge=bench.charged()-admission['charged_before']
            charged=actual_charge==250;rid=billing.get('reservation_id')
            if actual_charge not in (0,250):result.update(passed=False,state='failed',billing_failure='Unexpected ledger delta '+str(actual_charge))
            if rt is not None:
                try:rt.close()
                except BaseException as exc:result.update(passed=False,state='failed',cleanup_failure=repr(exc))
            if deadline is not None:
                result['whole_procedure_seconds_before_terminal_receipt']=deadline.elapsed()
                if deadline.elapsed()>=240:result.update(passed=False,state='failed',deadline_exceeded=True)
            if rt is not None:result.update(processes=rt.records,HTTP_calls=rt.capture.count,HTTP_nonhealth_calls=rt.capture.nonhealth,HTTP_capture_bytes=rt.capture.total,peak_owned_storage_bytes=rt.storage_peak,physical_owner=str(rt.owner))
            result.update(new_charge_seconds=actual_charge,charged_total_seconds=bench.charged(),reservation_id=rid,reserved_seconds=250 if rid else 0,released_unspent_reservation_seconds=250 if rid and not charged else 0,data_retained=True)
            if charged:
                bench.event(event='PHASE_CLOSED',phase=SCOPE,path=str(paths.diagnostic_case()),state=result['state'],failure=result.get('failure'))
            if rid:
                bench.event(event='GROUP_RESERVATION_CLOSED',phase=SCOPE,path=str(paths.diagnostic_case()),reservation_id=rid,released_reserved_seconds=0 if charged else 250,charged_total_seconds=bench.charged(),state=result['state'],rule='fixed250 spent/no refund if charged; otherwise close unspent preactivation reservation')
                sync()
            write_new(HERE/'result.json',result)
            if deadline is not None and deadline.elapsed()>=240:
                result.update(passed=False,state='failed',deadline_exceeded_after_terminal_write=True)
                write_new(HERE/'deadline-failure.json',result)
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['execute']);p.add_argument('--admission-sha256',required=True);args=p.parse_args()
    result=execute(args.admission_sha256);print(json.dumps(result,ensure_ascii=False));raise SystemExit(0 if result['passed'] else 1)
if __name__=='__main__':main()
