"""One frozen Qdrant-only dynamic-file procedure. Import/prepare never activate."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, hashlib, importlib.util, json, os, socket, stat, subprocess, sys, threading, time, traceback, uuid
import psutil

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
BASE=HERE.parent
OUT=HERE/'diagnostic'
OWNER=BASE/'ir32/d01'
PLAN=HERE/'diagnostic-plan.json'
SCOPE='qdrant_payload_index_dynamic_inventory_v3_single_v1'
CAP=256*1024**2
sys.path.insert(0,str(BASE))
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def identity(p):return dict(path=str(p),bytes=Path(p).stat().st_size,sha256=sha(p))
def save(p,v):
    p=Path(p);p.parent.mkdir(exist_ok=True,parents=True)
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
def update_existing(p,v):
    raw=(json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    with Path(p).open('r+b') as f:f.seek(0);f.write(raw);f.truncate();f.flush();os.fsync(f.fileno())
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def collect_bounded(collector,deadline,cleanup=False):
    remaining=deadline.remaining(cleanup=cleanup)
    require(remaining>2,'No time remains for inventory and terminal evidence')
    collector.max_elapsed_seconds=min(45,remaining-2)
    value=collector.collect()
    deadline.remaining(cleanup=cleanup)
    value['diagnostic_collect_max_seconds']=collector.max_elapsed_seconds
    return value
def load(name,p):
    spec=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
def dependencies():
    return [Path(__file__),HERE/'DIAGNOSTIC-PLAN.md',BASE/'storage_inventory_v3.py',BASE/'live_inventory_retry_v3.py',BASE/'admission.py',BASE/'bench.py',BASE/'c32-online-epochs-shortpath-20261106/paths.py',BASE/'c32-online-epochs-shortpath-20261106/qdrant-check/probe.py']
def prepare():
    old=read(BASE/'c32-online-epochs-shortpath-20261106/qdrant-check/plan.json')
    stock=read(BASE/'c32-online-epochs-memory-resume-20261106/post-observation-stock.json')
    roots=[x['root'] for x in stock['roots']]
    require(len(roots)==16 and len(set(roots))==14,'Original inventory root shape changed')
    p=dict(schema='single_dynamic_qdrant_inventory_plan_v1',scope=SCOPE,physical_owner=str(OWNER),runtime=old['runtime'],collection_name='jm_c032_gateway_1d1a61000001',collection_body=old['collection_body'],required_keyword_indexes=old['required_keyword_indexes'],roots=roots,original_roots_receipt=identity(BASE/'c32-online-epochs-memory-resume-20261106/post-observation-stock.json'),storage_cap_bytes=CAP,epochs=24,points=256,epoch_spacing_seconds=3,HTTP_business_count=83,HTTP_health_count=1,HTTP_total_count=84,HTTP_capture_cap_bytes=48*1024**2,work_seconds=200,cleanup_seconds=40,outer_seconds=240,charge_seconds=250,expected_charged_before=64412,full_roots_samples=2,collector_max_attempts=3,collector_deadline_seconds=45,watch_interval_seconds=.025,watch_rounds_cap=8192,watch_events_cap=4096,watch_bytes_cap=8*1024**2,dependencies=[identity(p) for p in dependencies()],no_retry_or_restart=True,coverage_absence_is_failure=True)
    p['require_scan_interval_turnover']=True
    require(sha(p['runtime']['path'])==p['runtime']['sha256'],'Old Qdrant binary changed')
    save(PLAN,p);print(json.dumps(dict(prepared=True,plan=identity(PLAN),services_started=0,new_charge_seconds=0)))
def validate(admission_sha,readiness_sha):
    require(sha(HERE/'diagnostic-admission.json')==admission_sha,'Admission SHA changed')
    require(sha(HERE/'diagnostic-readiness.json')==readiness_sha,'Readiness SHA changed')
    p=read(PLAN);a=read(HERE/'diagnostic-admission.json');r=read(HERE/'diagnostic-readiness.json')
    require(a['admitted'] and a['scope']==p['scope']==SCOPE and a['plan_sha256']==sha(PLAN),'Diagnostic scope/plan not admitted')
    require(a['readiness_sha256']==readiness_sha and r['passed'] and r['plan_sha256']==sha(PLAN),'Offline readiness missing')
    require(a['charged_before']==64412 and a['projected_bytes']==CAP,'Diagnostic budget/storage drift')
    require(p['dependencies']==[identity(x) for x in dependencies()],'Diagnostic dependencies changed')
    require(sha(p['runtime']['path'])==p['runtime']['sha256'],'Frozen Qdrant changed')
    require(not OWNER.exists() and not OUT.exists(),'Single diagnostic already consumed; no repeat')
    for row in r['artifacts']:require(identity(row['path'])==row,'Readiness artifact changed')
    return p,a
def points(epoch,keys):
    out=[]
    for i in range(1,257):
        vector=[0.0]*512;vector[(i-1)%512]=1.0
        payload={k:f'ir32-e{epoch:02d}-p{i:03d}-k{n}-synthetic' for n,k in enumerate(keys)}
        payload['diagnostic_synthetic']=True
        out.append(dict(id=i,vector=vector,payload=payload))
    return out
def runtime_module():
    m=load('_inventory_v3_old_qdrant_runtime',BASE/'c32-online-epochs-shortpath-20261106/qdrant-check/probe.py')
    m.HERE=OUT;m.SCOPE=SCOPE;m.paths.DIAGNOSTIC_ROOT=BASE/'ir32'
    return m
def make_runtime(m,p,deadline,collector):
    class Capture(m.Capture):
        def __init__(self,root):
            super().__init__(root)
            # All names and identities exist before either full-root sample.
            # Later HTTP evidence changes contents only, without CREATE_NEW.
            for n in range(1,85):
                for suffix in ('.request','.response','.json'):
                    with (self.root/f'{n:06d}{suffix}').open('xb') as f:f.flush();os.fsync(f.fileno())
        def record(self,method,url,body,status,headers,response,complete,error=None):
            require(self.count<84 and len(body)<=2*1024**2,'Fixed HTTP count/body cap exceeded')
            self.count+=1;self.nonhealth+=not url.endswith('/healthz');prefix=self.root/f'{self.count:06d}'
            meta=dict(method=method,url=url,request_sha256=hashlib.sha256(body).hexdigest(),request_bytes=len(body),status=status,response_headers=headers,response_sha256=hashlib.sha256(response).hexdigest(),response_bytes=len(response),response_complete=complete,error=error)
            raw=m.rawjson(meta);self.total+=len(body)+len(response)+len(raw)
            require(self.total<=48*1024**2,'Fixed HTTP evidence cap exceeded')
            for suffix,data in [('.request',body),('.response',response),('.json',raw)]:
                with Path(str(prefix)+suffix).open('r+b') as f:f.seek(0);f.write(data);f.truncate();f.flush();os.fsync(f.fileno())
    m.Capture=Capture
    class Runtime(m.Runtime):
        def monitor(self,force=False):
            self.deadline.remaining(cleanup=True)
            if not force and time.monotonic()-self.monitored<1:return
            if not hasattr(self,'storage_collector'):
                self.storage_collector=collector([self.owner,HERE],OUT/'own-inventory.jsonl',allowed_retry_roots=[self.dep/'qdrant-storage'])
            stock=collect_bounded(self.storage_collector,self.deadline,getattr(self,'_cleanup',False));self.monitored=time.monotonic()
            require(stock['logical_bytes'] is not None and stock['allocated_bytes'] is not None and not stock['errors'],'Own inventory incomplete')
            used=max(stock['gate_bytes'],stock.get('conservative_guard_bytes',0));self.storage_peak=max(self.storage_peak,used)
            memory=psutil.virtual_memory().available;disk=psutil.disk_usage(BASE.anchor).free
            m.append(OUT/'resource-samples.jsonl',dict(elapsed_seconds=self.deadline.elapsed(),owned_gate_bytes=stock['gate_bytes'],conservative_guard_bytes=used,available_memory_bytes=memory,free_disk_bytes=disk))
            require(used<=CAP,'Fixed256MiB diagnostic storage limit exceeded')
            require(memory>=7*1024**3 and disk>=32*1024**3,'Original live memory/disk floor')
        def start(self,index):
            require(index==0 and not self.records,'Exactly one Qdrant start; no restart')
            self.deadline.remaining();require(sha(p['runtime']['path'])==p['runtime']['sha256'],'Qdrant identity changed')
            yaml=m.YAML(typ='safe');m.paths.verify_qdrant_config(yaml.load(self.config.read_text(encoding='utf-8')),self.owner,self.http,self.grpc)
            env=os.environ.copy()
            for k in list(env):
                if k.startswith(('QDRANT__','LLAMA_ARG_')):env.pop(k)
            temp=self.dep/'process-temp/qdrant';temp.mkdir(parents=True)
            env.update(GOMAXPROCS='4',RUN_MODE='development',MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='0',L3_ACCEPT_LLAMA_DEVICE='cpu',L3_ACCEPT_LLAMA_THREADS='4',TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp))
            for sock in self.leases:sock.close()
            self.leases=[];outputs=[]
            for name in ('stdout','stderr'):
                f=(self.dep/f'qdrant-0.{name}.log').open('xb');outputs.append(f);self.handles.append(f)
            import native_stack
            self.process=subprocess.Popen([p['runtime']['path'],'--config-path',str(self.config)],cwd=self.dep,env=env,stdin=subprocess.DEVNULL,stdout=outputs[0],stderr=outputs[1],**native_stack._hidden_console())
            self.record=dict(index=0,pid=self.process.pid,create_time=None,argv=[p['runtime']['path'],'--config-path',str(self.config)],stopped=False,descendants=[]);self.records.append(self.record)
            self.record['create_time']=psutil.Process(self.process.pid).create_time()
            save(OUT/'process-0.json',self.record)
            until=min(self.deadline.work_end,time.monotonic()+15)
            for _ in range(64):
                self.deadline.remaining(until=until)
                if {self.http,self.grpc}<=self.owned_listeners():break
                time.sleep(min(.25,self.deadline.remaining(until=until)))
            require({self.http,self.grpc}<=self.owned_listeners(),'Listener startup bound')
            status,_=self.rpc('GET','/healthz',health=True,until=until);require(status==200,'Single health request failed')
    return Runtime(p,deadline)
class Watch:
    def __init__(self,storage,deadline):
        self.storage=Path(storage);self.deadline=deadline;self.stop=threading.Event();self.errors=[];self.created=set();self.disappeared=set();self.rounds=0;self.events=0;self.bytes=0
        self.thread=threading.Thread(target=self.run,daemon=False)
    def run(self):
        prior={}
        try:
            while not self.stop.is_set():
                self.deadline.remaining();self.rounds+=1;require(self.rounds<=8192,'Watcher round cap')
                now={}
                for p in self.storage.glob('collections/*/0/segments/*/payload_index/*'):
                    if p.suffix not in ('.sst','.log'):continue
                    try:st=p.lstat()
                    except FileNotFoundError:continue
                    require(not(getattr(st,'st_file_attributes',0)&1024) and stat.S_ISREG(st.st_mode),'Nonplain watched object')
                    now[str(p)]=(st.st_dev,st.st_ino)
                for kind,items in [('created',set(now.items())-set(prior.items())),('disappeared',set(prior.items())-set(now.items()))]:
                    for path,fileid in sorted(items):
                        self.events+=1;require(self.events<=4096,'Watcher event cap')
                        row=dict(event=kind,path=path,identity=list(fileid),elapsed_seconds=self.deadline.elapsed());raw=(json.dumps(row)+'\n').encode();self.bytes+=len(raw);require(self.bytes<=8*1024**2,'Watcher byte cap')
                        with (OUT/'file-turnover.jsonl').open('ab') as f:f.write(raw);f.flush();os.fsync(f.fileno())
                        (self.created if kind=='created' else self.disappeared).add((path,fileid))
                prior=now;self.stop.wait(.025)
        except BaseException as exc:self.errors.append(repr(exc))
    def close(self):self.stop.set();self.thread.join(timeout=min(2,self.deadline.remaining(cleanup=True)));require(not self.thread.is_alive(),'Watcher did not close')
    def result(self):return dict(rounds=self.rounds,events=self.events,bytes=self.bytes,created=len(self.created),disappeared=len(self.disappeared),created_then_disappeared=len(self.created&self.disappeared),errors=self.errors)
def procedure(rt,m,p,collector):
    rt.start(0);base='/collections/'+p['collection_name']
    # Create its exclusive policy/history before concurrent collection begins.
    full_collector=collector(p['roots'],OUT/'full-roots-inventory.jsonl',allowed_retry_roots=[rt.dep/'qdrant-storage'])
    watch=Watch(rt.dep/'qdrant-storage',rt.deadline);watch.thread.start();scanrows=[];scanerrors=[];scanthread=None;scan_coverage=[]
    def scan_twice():
        try:
            c=full_collector
            for n in range(2):
                before=len(watch.created&watch.disappeared);begin=rt.deadline.elapsed()
                result=collect_bounded(c,rt.deadline);require(not result['errors'] and result['logical_bytes'] is not None,'Full inventory incomplete')
                require(max(result['gate_bytes'],result.get('conservative_guard_bytes',0))<24*1024**3,'Original aggregate early gate')
                scan_coverage.append(dict(index=n+1,started_elapsed_seconds=begin,finished_elapsed_seconds=rt.deadline.elapsed(),target_created_then_disappeared_during_scan=max(0,len(watch.created&watch.disappeared)-before),natural_retry_triggered=result.get('retry_attempts',1)>1,retry_attempts=result.get('retry_attempts',1)))
                update_existing(OUT/f'full-roots-{n+1}.json',result);scanrows.append(result)
        except BaseException as exc:scanerrors.append(repr(exc))
    try:
        require(m.checked_rpc(rt,'PUT',base,p['collection_body']) is True,'Collection creation not true')
        for key in p['required_keyword_indexes']:m.checked_rpc(rt,'PUT',base+'/index?wait=true',dict(field_name=key,field_schema='keyword'),True)
        start=time.monotonic()
        for epoch in range(24):
            rt.deadline.remaining();require(not watch.errors and not scanerrors,'Background observer/scanner failed')
            m.checked_rpc(rt,'PUT',base+'/points?wait=true',dict(points=points(epoch,p['required_keyword_indexes'])),True)
            payload={key:f'ir32-epoch{epoch:02d}-updated-k{n}-synthetic' for n,key in enumerate(p['required_keyword_indexes'])}
            m.checked_rpc(rt,'POST',base+'/points/payload?wait=true',dict(payload=payload,points=list(range(1,257))),True)
            m.checked_rpc(rt,'POST',base+'/points/delete?wait=true',dict(points=list(range(1,129))),True)
            if epoch==0:scanthread=threading.Thread(target=scan_twice,daemon=False);scanthread.start()
            target=start+(epoch+1)*3
            while time.monotonic()<target:
                rt.deadline.remaining();require(not watch.errors and not scanerrors,'Background work failed');time.sleep(min(.1,target-time.monotonic()))
        info=m.checked_rpc(rt,'GET',base);require(info['points_count']==128 and set(info['payload_schema'])==set(p['required_keyword_indexes']),'Final collection/index count')
        found=m.checked_rpc(rt,'POST',base+'/points',dict(ids=list(range(129,257)),with_payload=True,with_vector=False));require(len(found)==128 and {x['id'] for x in found}==set(range(129,257)),'Final readback IDs')
        require(all(all(x['payload'][k]==v for k,v in payload.items()) for x in found),'Final payload readback')
        scanthread.join(timeout=rt.deadline.remaining());require(not scanthread.is_alive() and not scanerrors and len(scanrows)==2,'Two full-root scans did not finish')
    finally:
        watch_close_error=None
        try:watch.close()
        except BaseException as exc:watch_close_error=repr(exc)
        try:join_remaining=max(0,rt.deadline.remaining(cleanup=True)-2)
        except TimeoutError:join_remaining=0
        if scanthread is not None and scanthread.is_alive():scanthread.join(timeout=join_remaining)
        still_alive=scanthread.is_alive() if scanthread else False
        save(OUT/'turnover-result.json',watch.result());save(OUT/'scanner-result.json',dict(completed_full_scans=len(scanrows),errors=scanerrors,thread_still_alive=still_alive,watch_close_error=watch_close_error,scan_coverage=scan_coverage,real_retry_coverage=any(x['natural_retry_triggered'] for x in scan_coverage),retry_coverage_note='If no natural retry was triggered, real turnover observation is separate from synthetic retry coverage.'))
        require(not still_alive,'Inventory worker did not exit within shared outer deadline')
        require(watch_close_error is None,'File observer did not close within shared outer deadline')
    require(not watch.errors and watch.created&watch.disappeared,'INSUFFICIENT_DYNAMIC_COVERAGE')
    require(any(x['target_created_then_disappeared_during_scan']>0 for x in scan_coverage),'INSUFFICIENT_SCAN_INTERVAL_DYNAMIC_COVERAGE')
    require(rt.capture.count==84 and rt.capture.nonhealth==83,'Fixed operation count mismatch')
def execute(admission_sha,readiness_sha):
    p,a=validate(admission_sha,readiness_sha);m=runtime_module();collector=load('_qdrant_inventory_v3_collector',BASE/'live_inventory_retry_v3.py').LiveInventory
    import bench
    rt=None;deadline=None;rid=None;reserved=False;result=dict(passed=False,scope=SCOPE,state='preparing',no_performance_load=True)
    with bench.dispatch_guard(SCOPE):
        try:
            validate(admission_sha,readiness_sha);require(bench.charged()==64412,'Ledger changed before activation')
            require(86400-64412-14640-1000-5200>=250,'Future ABBA financial hold unavailable')
            require(psutil.virtual_memory().available>=8*1024**3 and psutil.disk_usage(BASE.anchor).free>=32*1024**3+CAP,'Precharge memory/disk gate')
            OUT.mkdir();deadline=m.Deadline()
            for name in ('file-turnover.jsonl','resource-samples.jsonl','events.jsonl','full-roots-1.json','full-roots-2.json'):
                with (OUT/name).open('xb') as f:f.flush();os.fsync(f.fileno())
            rt=make_runtime(m,p,deadline,collector);rt.monitor(True)
            rid=uuid.uuid4().hex;bench.event(event='GROUP_RESERVED',phase=SCOPE,path=str(OWNER),reservation_id=rid,reserved_seconds=250,charged_total_seconds=64412,rule='Separate fixed Qdrant dynamic inventory diagnostic reservation; no activation yet');reserved=True
            bench.event(event='LOAD_CHARGED_BEFORE_ACTIVATION',phase=SCOPE,path=str(OWNER),reservation_id=rid,arm='QDRANT_DYNAMIC_INVENTORY',charged_seconds=250,charged_total_seconds=64662,rule='One bounded Qdrant-only dynamic-file procedure; 200 work+40 cleanup+10 accounting; failures retained')
            with (BASE/'load-ledger.jsonl').open('ab') as f:f.flush();os.fsync(f.fileno())
            save(OUT/'activation.json',dict(pid=os.getpid(),create_time=psutil.Process().create_time(),plan_sha256=sha(PLAN),admission_sha256=admission_sha,reservation_id=rid,charged_seconds=250))
            procedure(rt,m,p,collector);result.update(passed=True,state='complete')
        except BaseException as exc:result.update(passed=False,state='failed',failure=repr(exc),traceback=traceback.format_exc())
        finally:
            if rt is not None:
                try:rt._cleanup=True;rt.close();rt.data_manifest('closed')
                except BaseException as exc:result.update(passed=False,state='failed',cleanup_failure=repr(exc))
            actual=bench.charged()-64412;require(actual in (0,250),'Unexpected diagnostic ledger delta')
            if rid is not None:
                rows=[json.loads(line) for line in (BASE/'load-ledger.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
                reserved=any(row.get('event')=='GROUP_RESERVED' and row.get('reservation_id')==rid for row in rows)
            if actual:
                bench.event(event='PHASE_CLOSED',phase=SCOPE,path=str(OWNER),state=result['state'],failure=result.get('failure'))
            if reserved:bench.event(event='GROUP_RESERVATION_CLOSED',phase=SCOPE,path=str(OWNER),reservation_id=rid,released_reserved_seconds=250-actual,charged_total_seconds=bench.charged(),state=result['state'],rule='Release only unspent paper reservation; never refund charged failure')
            if deadline is not None:
                result['wall_seconds']=deadline.elapsed()
                if result['wall_seconds']>=240:result.update(passed=False,state='failed',outer_deadline_exceeded=True)
            result.update(new_charge_seconds=actual,charged_total_seconds=bench.charged(),remaining_reserved_seconds=0,physical_owner=str(OWNER),data_retained=True)
            if rt is not None:result.update(processes=rt.records,HTTP_calls=rt.capture.count,HTTP_nonhealth_calls=rt.capture.nonhealth,HTTP_capture_bytes=rt.capture.total,peak_owned_storage_bytes=rt.storage_peak)
            save(OUT/'result.json',result)
            with (BASE/'load-ledger.jsonl').open('ab') as f:f.flush();os.fsync(f.fileno())
    print(json.dumps(result,ensure_ascii=False));return 0 if result['passed'] else 2
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['prepare','execute']);ap.add_argument('--admission-sha256');ap.add_argument('--readiness-sha256');args=ap.parse_args()
    if args.action=='prepare':prepare()
    else:raise SystemExit(execute(args.admission_sha256,args.readiness_sha256))
