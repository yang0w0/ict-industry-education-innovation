"""Local live demonstration. All latency observations come from native loadgen."""
import argparse
import copy
import csv
import datetime as dt
import errno
import hashlib
import io
import json
import os
from pathlib import Path
from contextlib import ExitStack
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
import urllib.parse
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from browser_lifecycle import BrowserSessions

try:
    import yaml
except ImportError:
    raise SystemExit('请先执行：python -m pip install -r tools/live-demo/requirements.txt')

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SHOWCASE = json.loads((HERE/'showcase.json').read_text(encoding='utf-8'))
SIDES = [('baseline', '基线 · 轮询 / 无缓存'), ('gateway', '网关 · L3 关闭'), ('l3', '网关 · L3 开启')]
FLAGS = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
SUFFIX = '.exe' if os.name == 'nt' else ''


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def request(url, value=None, method=None, headers=None, timeout=3):
    data = json.dumps(value).encode() if value is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={'Content-Type': 'application/json', **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read())


def epoch(value):
    value=dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    return (value-dt.datetime(1970,1,1,tzinfo=dt.timezone.utc)).total_seconds()


def scheduled_epoch(row):
    cached=row.get('_scheduled_epoch')
    return cached if cached is not None else epoch(row['scheduled_at'])


def finished_epoch(row):
    cached=row.get('_finished_epoch')
    return cached if cached is not None else epoch(row['finished_at'])


def live_row(line):
    row=json.loads(line)
    if 'scheduled_at' in row:row['_scheduled_epoch']=epoch(row['scheduled_at'])
    if 'finished_at' in row:row['_finished_epoch']=epoch(row['finished_at'])
    return row


def percentile(values, q=.99):
    if not values:
        return None
    values = sorted(values)
    x = (len(values)-1)*q
    low = int(x)
    return values[low]+(values[min(low+1,len(values)-1)]-values[low])*(x-low)


def statistics(rows, now=None, elapsed=None):
    measured = [r for r in rows if not r['warmup']]
    success = [r for r in measured if not r['failed']]
    ttft = [r['ttft_ms'] for r in success if r['ttft_ms'] is not None]
    # Identical new-request cohort, including neither HIT nor MERGED zeros.
    tpot = [r['tpot_ms'] for r in success if r['kind']=='new' and r['tpot_ms'] is not None]
    decode = [r['decode_tpot_ms'] for r in success if r['kind']=='new' and r['decode_tpot_ms'] is not None]
    mean = lambda v: sum(v)/len(v) if v else None
    first = min((scheduled_epoch(r) for r in measured), default=None)
    last = max((finished_epoch(r) for r in success), default=None)
    span = last-first if first is not None and last is not None else None
    hits = sum(r['cache_status']=='HIT' for r in success)
    repeats = [r for r in measured if r['kind']=='repeat']
    repeat_hits = sum(not r['failed'] and r['cache_status']=='HIT' and r['cache_layer']=='L3' for r in repeats)
    bins = {}
    if first is not None and elapsed and elapsed>10:
        for r in success:
            second = int(finished_epoch(r)-first)
            bins[second] = bins.get(second,0)+1
    interior = list(range(5, int(elapsed)-5)) if elapsed and elapsed>10 else []
    steady = mean([bins.get(i,0) for i in interior])
    result = dict(measured=len(measured),success=len(success),errors=len(measured)-len(success),
        error_pct=100*(len(measured)-len(success))/len(measured) if measured else None,
        ttft_mean=mean(ttft),ttft_p99=percentile(ttft),tpot_mean=mean(tpot),tpot_p99=percentile(tpot),
        decode_tpot_mean=mean(decode),decode_tpot_p99=percentile(decode),
        ttft_samples=len(ttft),tpot_samples=len(tpot),hit_pct=100*hits/len(success) if success else None,
        semantic_repeat_requests=len(repeats),semantic_repeat_hits=repeat_hits,
        semantic_repeat_recall_pct=100*repeat_hits/len(repeats) if repeats else None,
        merged=sum(r['cache_status']=='MERGED' for r in success),
        layers={k:sum(r['cache_status']=='HIT' and r['cache_layer']==k for r in success) for k in ['L1','L2','L3']},
        throughput=len(success)/span if span and span>0 else None,steady_qps=steady,
        new_cache_hits=sum(r['kind']=='new' and r['cache_status'] in ['HIT','MERGED'] for r in success),
        output_invalid=sum(not r['output_valid'] or r['output_units']!=32 for r in success),
        dispatch_lag_p99=percentile([r['dispatch_lag_ms'] for r in measured]),
        backends={k:sum(r['backend_id']==k for r in success) for k in sorted({r['backend_id'] for r in success if r['backend_id']})})
    if now is not None:
        recent=[r for r in measured if now-5<finished_epoch(r)<=now]
        good=[r for r in recent if not r['failed']]
        window = min(5,max(.01,now-first)) if first is not None else 5
        result['qps']=len(good)/window
        result['window_ttft']=mean([r['ttft_ms'] for r in good if r['ttft_ms'] is not None])
        result['window_tpot']=mean([r['tpot_ms'] for r in good if r['kind']=='new' and r['tpot_ms'] is not None])
    return result


def redact(value):
    if isinstance(value,dict):
        return {k: ('<redacted>' if k in ['api_key','api_keys','admin_api_keys','authorization'] else redact(v)) for k,v in value.items()}
    if isinstance(value,list):
        return [redact(v) for v in value]
    return value


class Demo:
    def __init__(self, args):
        self.args=args
        self.root=REPO/'tmp'/'live-demo'/dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        self.root.mkdir(parents=True)
        self.lock=threading.RLock()
        self.closed=threading.Event()
        self.browser=BrowserSessions(self.closed,getattr(args,'browser_timeout',120),getattr(args,'browser_close_grace',5))
        self.procs=[]
        self.gateways={}
        self.collections=[]
        self.vector_retirements=[]
        self.latest={}
        self.owner=[]
        self.business='sk-demo-'+os.urandom(16).hex()
        self.admin='sk-admin-'+os.urandom(16).hex()
        self.env={**os.environ,'MAAS_GATEWAY_PROJECT_ROOT':str(REPO)}
        if SHOWCASE.get('go_experiment'):self.env['GOEXPERIMENT']=SHOWCASE['go_experiment']
        if getattr(args,'go_procs',0):self.env['GOMAXPROCS']=str(args.go_procs)
        self.state={'application':'routecache-live-demo','browser_lifecycle':self.browser.settings,'status':'starting','ready':False,'busy':False,'phase':'准备运行环境','active':None,'events':[],
            'updated_at':None,'round':0,'showcase':SHOWCASE,'settings':{'rps':args.rps,'seconds':args.seconds,'workload':getattr(args,'workload',SHOWCASE['workload'])},'results':{'exact':None,'semantic':None},
            'variants':{k:{'name':name,'status':'pending','metrics':None,'series':[],'debug':None} for k,name in SIDES}}

    def event(self,text):
        with self.lock:
            self.state['phase']=text
            self.state['events'].append({'time':dt.datetime.now().strftime('%H:%M:%S'),'text':text})
            self.state['events']=self.state['events'][-30:]

    def snapshot(self):
        with self.lock:
            return copy.deepcopy(self.state)

    def spawn(self,cmd,label,env=None,cwd=None,log_path=None):
        with self.lock:
            if self.closed.is_set():raise RuntimeError('演示已停止')
            with (log_path or self.root/(label+'.log')).open('x',encoding='utf-8') as log:
                flags=FLAGS
                process_env=env or self.env
                if str(cmd[0])==str(getattr(self,'binaries',{}).get('loadgen')) and SHOWCASE.get('loadgen_go_procs',0):
                    process_env={**process_env,'GOMAXPROCS':str(SHOWCASE['loadgen_go_procs'])}
                if os.name=='nt' and str(cmd[0])==str(getattr(self,'binaries',{}).get('loadgen')) and getattr(self.args,'loadgen_priority',SHOWCASE.get('loadgen_priority','normal'))=='above-normal':
                    flags|=subprocess.ABOVE_NORMAL_PRIORITY_CLASS
                p=subprocess.Popen([str(x) for x in cmd],cwd=cwd or self.root,env=process_env,stdout=log,stderr=log,creationflags=flags)
            self.procs.append(p)
            self.owner.append({'pid':p.pid,'label':label,'executable':str(cmd[0])})
            save(self.root/'owned-processes.json',self.owner)
            return p

    def run_checked(self,cmd,label,log_path=None):
        p=self.spawn(cmd,label,cwd=REPO,log_path=log_path)
        code=p.wait()
        if self.closed.is_set():raise RuntimeError('演示已停止')
        if code:raise subprocess.CalledProcessError(code,cmd)

    def stop_process(self,p):
        if p.poll() is None:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait(timeout=5)

    def ready(self,url,p,seconds=120):
        deadline=time.monotonic()+seconds
        while not self.closed.is_set() and time.monotonic()<deadline:
            if p.poll() is not None:raise RuntimeError('依赖退出：'+url+'；检查本轮运行日志')
            try:
                with urllib.request.urlopen(url,timeout=1) as r:
                    if r.status==200:return
            except OSError:pass
            self.closed.wait(.2)
        raise RuntimeError('依赖未就绪：'+url)

    def prepare(self):
        try:
            self.go=self.args.go or shutil.which('go') or str(REPO.parent/'tools/go127/bin'/('go'+SUFFIX))
            native=self.args.l3_tools.resolve()
            self.native=native
            self.qbin=native/'qdrant'/('qdrant'+SUFFIX)
            self.llama=native/'llamacpp'/('llama-server'+SUFFIX)
            self.cpu_llama=self.llama
            self.model_backend='CPU'
            self.embed_model=native/'models/bge-small-zh-v1.5-f16.gguf'
            self.rank_model=native/'models/bge-reranker-base-q4_k_m.gguf'
            for path in [self.qbin,self.llama,self.embed_model,self.rank_model]:
                if not path.is_file():raise RuntimeError('缺少真实L3依赖：'+str(path)+'；使用 --l3-tools 指定依赖目录')
            self.configure_model_device()
            base=self.args.port
            self.qport,self.eport,self.rport=base+10,base+12,base+13
            self.ports={k:[base+100+n*self.args.nodes+i for i in range(self.args.nodes)] for n,(k,_) in enumerate(SIDES)}
            self.urls={k:f'http://127.0.0.1:{base+1+i}' for i,(k,_) in enumerate(SIDES)}
            for port in [base+1,base+2,base+3,base+10,base+11,base+12,base+13]+sum(self.ports.values(),[]):
                with socket.socket() as sock:sock.bind(('127.0.0.1',port))
            self.event('载入交付运行文件' if getattr(self.args,'binaries_dir',None) else '编译当前网关、模拟后端和原生压测器')
            self.binaries={}
            for name,package in [('gateway','./cmd/gateway'),('mock','./services/mock-backend'),('loadgen','./tools/loadgen')]:
                if getattr(self.args,'binaries_dir',None):
                    output=self.args.binaries_dir.resolve()/(name+SUFFIX)
                    if not output.is_file():raise RuntimeError('缺少交付运行文件：'+str(output))
                    self.binaries[name]=output
                    continue
                output=self.root/(name+SUFFIX)
                self.run_checked([self.go,'build','-o',str(output),package],'build-'+name)
                self.binaries[name]=output
            self.cfg=yaml.safe_load(self.args.config.read_text(encoding='utf-8-sig'))
            self.cfg['server']['unencrypted_http2']=getattr(self.args,'http2',SHOWCASE.get('http2',False))
            self.cfg['server']['http2_max_concurrent_streams']=SHOWCASE.get('http2_max_streams',0)
            self.cfg.setdefault('upstream',{})['unencrypted_http2']=getattr(self.args,'http2',SHOWCASE.get('http2',False))
            if 'upstream_http2' in SHOWCASE:self.cfg['upstream']['unencrypted_http2']=SHOWCASE['upstream_http2']
            self.cfg['routing']['prediction_guard']=dict(enabled=True,mode='enforce',window_samples=128,
                min_samples=8,uncertainty_ms=25,weighted_cost_max_delta=.12,
                weighted_tpot_max_ratio=0,weighted_inflight_max=0)
            if SHOWCASE.get('routing_weights'):
                self.cfg['routing']['weights'].update(SHOWCASE['routing_weights'])
            if SHOWCASE.get('prediction_guard_mode'):
                self.cfg['routing']['prediction_guard']['mode']=SHOWCASE['prediction_guard_mode']
            if getattr(self.args,'vector_search_concurrency',None) is not None:
                self.cfg['cache']['l3']['vector_store']['search_concurrency']=self.args.vector_search_concurrency
            if getattr(self.args,'routing_concurrency',None) is not None:
                self.cfg['routing']['max_concurrency_per_instance']=self.args.routing_concurrency
            if getattr(self.args,'index_refresh_ms',None) is not None:
                self.cfg['cache']['l3'].setdefault('stage1',{})['index_refresh_ms']=self.args.index_refresh_ms
            if getattr(self.args,'local_budget_ms',None) is not None:
                self.cfg['cache']['l3'].setdefault('stage1',{})['local_budget_us']=self.args.local_budget_ms*1000
            qcfg={'log_level':'WARN','telemetry_disabled':True,'storage':{'storage_path':str(self.root/'qdrant-storage'),
                'snapshots_path':str(self.root/'qdrant-snapshots'),'temp_path':str(self.root/'qdrant-temp'),
                'wal':{'wal_capacity_mb':1,'wal_segments_ahead':0},'performance':{'max_search_threads':getattr(self.args,'qdrant_search_threads',4),'max_optimization_threads':2}},
                'service':{'host':'127.0.0.1','http_port':self.qport,'grpc_port':self.qport+1,'enable_cors':False}}
            qpath=self.root/'qdrant.yaml';qpath.write_text(yaml.safe_dump(qcfg),encoding='utf-8')
            self.event('启动独立Qdrant、真实BGE embedding和reranker')
            qp=self.spawn([self.qbin,'--config-path',qpath],'qdrant')
            self.qdrant=qp
            self.ready(f'http://127.0.0.1:{self.qport}/readyz',qp,30)
            self.models=[]
            self.start_models('initial')
            self.event(f'启动三组独立模拟后端，每组{self.args.nodes}个节点')
            statuses={}
            for k,ports in self.ports.items():
                statuses[k]=[]
                for i,port in enumerate(ports):
                    cmd=[self.binaries['mock'],'-addr',f'127.0.0.1:{port}','-node-id',f'{k}-{i+1:02d}','-model-name','mock',
                        '-base-latency-ms','20','-tpot-ms',str(2 if i%2==0 else 3),'-tokens-min','32','-tokens-max','32',
                        '-max-inflight','8000','-queue-threshold','48','-queue-slope-ms','4','-max-queue-delay-ms','400',
                        '-tpot-batch-profile','legacy','-tpot-batch-threshold','24','-tpot-batch-slope','0.03',
                        '-tpot-max-multiple','4','-prefix-cache-capacity','512','-diagnostic-timings']
                    if getattr(self.args,'http2',SHOWCASE.get('http2',False)):cmd.append('-http2')
                    if SHOWCASE.get('http2_max_streams'):cmd.extend(['-http2-max-streams',str(SHOWCASE['http2_max_streams'])])
                    p=self.spawn(cmd,f'mock-{k}-{i}',{**self.env,'GOMAXPROCS':'1'})
                    self.ready(f'http://127.0.0.1:{port}/health',p,15)
                    statuses[k].append(request(f'http://127.0.0.1:{port}/admin/status'))
            self.backend_parameters=statuses
            save(self.root/'backend-parameters.json',statuses)
            self.start_gateways('preview')
            with self.lock:self.state.update(status='ready',ready=True,backend_parameters=statuses,source_config=str(self.args.config.relative_to(REPO)),native_l3=self.model_backend+' BGE + Qdrant',output_unit='Mock工作单位',warm_count=self.args.warm_count,l3_settings={'model_threads':self.args.model_threads,'concurrency':getattr(self.args,'l3_concurrency',2),'vector_search_concurrency':self.cfg['cache']['l3']['vector_store'].get('search_concurrency',0),'query_budget_ms':getattr(self.args,'query_budget_ms',100)})
            self.event('服务已就绪，可演示API或开始三组对照')
            if not self.args.no_auto_run:self.launch({'rps':self.args.rps,'seconds':self.args.seconds,'workload':self.args.workload})
        except Exception as e:
            with self.lock:self.state.update(status='failed',busy=False,error=str(e))
            self.event(str(e))
            save(self.root/'latest.json',self.snapshot())
            if self.args.exit_after_run:self.closed.set()

    def configure_model_device(self):
        mode=getattr(self.args,'model_device','auto')
        candidate=self.native/'llamacpp-cuda'/('llama-server'+SUFFIX)
        if mode!='cpu' and candidate.is_file():
            p=self.spawn([candidate,'--list-devices'],'model-devices')
            try:code=p.wait(timeout=15)
            except subprocess.TimeoutExpired:self.stop_process(p);code=-1
            devices=(self.root/'model-devices.log').read_text(encoding='utf-8',errors='replace')
            if code==0 and 'CUDA0:' in devices:
                self.llama=candidate
                self.model_backend='CUDA'
            elif mode=='cuda':raise RuntimeError('CUDA运行库未检测到可用CUDA设备，查看 model-devices.log')
            else:self.event('CUDA设备不可用，自动使用CPU模型服务')
        elif mode=='cuda':raise RuntimeError('缺少 llamacpp-cuda/llama-server；先安装对应CUDA运行库')
        self.record_model_runtime()

    def record_model_runtime(self):
        with self.llama.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
        self.model_runtime={'requested':getattr(self.args,'model_device','auto'),'backend':self.model_backend,
            'server':str(self.llama.relative_to(self.native)),'server_sha256':digest,
            'gpu_layers':99 if self.model_backend=='CUDA' else 0}
        save(self.root/'model-runtime.json',self.model_runtime)

    def start_models(self,label):
        for p in getattr(self,'models',[]):self.stop_process(p)
        self.models=[]
        try:self.start_model_pair(label)
        except Exception:
            if self.model_backend!='CUDA' or getattr(self.args,'model_device','auto')!='auto':raise
            for p in self.models:self.stop_process(p)
            self.models=[]
            self.llama,self.model_backend=self.cpu_llama,'CPU'
            self.event('CUDA模型启动失败，释放本次模型进程后自动回退CPU；原始日志已保留')
            self.record_model_runtime()
            self.start_model_pair(label+'-cpu')
        with self.lock:self.state['native_l3']=self.model_backend+' BGE + Qdrant'

    def start_model_pair(self,label):
        for name,path,port,mode,context,parallel in [('embedding',self.embed_model,self.eport,'--embedding',2048,8),('reranker',self.rank_model,self.rport,'--reranking',1024,4)]:
            device=['-ngl','99','--device','CUDA0'] if self.model_backend=='CUDA' else ['-ngl','0']
            p=self.spawn([self.llama,'-m',path,'--host','127.0.0.1','--port',str(port),mode,'-c',str(context),'-np',str(parallel),'-t',str(self.args.model_threads),'--no-webui',*device],label+'-'+name)
            self.models.append(p)
            self.ready(f'http://127.0.0.1:{port}/health',p)
        probe=request(f'http://127.0.0.1:{self.eport}/v1/embeddings',{'model':'BAAI/bge-small-zh-v1.5','input':['测试向量服务']},timeout=15)
        if len(probe['data'][0]['embedding'])!=512:raise RuntimeError('embedding维度不是512')
        request(f'http://127.0.0.1:{self.rport}/rerank',{'model':'BAAI/bge-reranker-base','query':'测试','documents':['测试文档']},timeout=15)

    def retire_collections(self,label):
        if not self.collections:return
        previous=list(self.collections)
        errors=[]
        for collection in previous:
            try:request(f'http://127.0.0.1:{self.qport}/collections/{collection}',method='DELETE',timeout=15)
            except Exception as error:errors.append({'collection':collection,'error':str(error)})
        if errors:
            # Windows may keep mapped segment files open. Restart only our
            # owned Qdrant into fresh storage; retain the old files as evidence.
            self.stop_process(self.qdrant)
            tag=hashlib.sha256(label.encode()).hexdigest()[:12]
            config=yaml.safe_load((self.root/'qdrant.yaml').read_text(encoding='utf-8'))
            for key,prefix in [('storage_path','qs'),('snapshots_path','qn'),('temp_path','qt')]:
                config['storage'][key]=str(self.root/(prefix+'-'+tag))
            path=self.root/('qdrant-'+tag+'.yaml')
            path.write_text(yaml.safe_dump(config),encoding='utf-8')
            self.qdrant=self.spawn([self.qbin,'--config-path',path],'qdrant-'+tag)
            self.ready(f'http://127.0.0.1:{self.qport}/readyz',self.qdrant,30)
        self.collections=[]
        self.vector_retirements.append({'label':label,'collections':previous,'errors':errors,
            'owned_vector_store_restarted':bool(errors),'historical_artifacts_retained':True})
        save(self.root/'vector-retirements.json',self.vector_retirements)

    def start_gateways(self,label):
        for p in self.gateways.values():self.stop_process(p)
        self.gateways={}
        self.retire_collections(label)
        # Qdrant creates deeply nested segment files; keep Windows paths short.
        collection='ld_'+hashlib.sha256((str(self.root)+'\0'+label).encode()).hexdigest()[:16]
        request(f'http://127.0.0.1:{self.qport}/collections/{collection}',{'vectors':{'size':512,'distance':'Cosine'},'wal_config':{'wal_capacity_mb':1}},'PUT',timeout=15)
        self.collections.append(collection)
        for k,_ in SIDES:
            cfg=copy.deepcopy(self.cfg)
            cfg['server']['listen']=self.urls[k].split('//')[1]
            cfg['auth'].update(api_keys=[self.business],admin_api_keys=[self.admin],allow_admin_with_api_key=False)
            cfg['logging'].update(access_log=False,level=getattr(self.args,'log_level',SHOWCASE.get('log_level','warn')))
            cfg['metrics']['enabled']=True
            cfg['models']=[cfg['models'][0]]
            cfg['models'][0].update(name='mock',backend_model='mock',cache_revision='live-'+label,
                endpoints=[{'id':f'{k}-{i+1:02d}','url':f'http://127.0.0.1:{p}','weight':1} for i,p in enumerate(self.ports[k])])
            cfg['cache']['enabled']=k!='baseline'
            cfg['prefix']['enabled']=k!='baseline'
            cfg['cache']['l3'].update(enabled=k=='l3',mode='enforce')
            cfg['cache']['l3']['query_budget_ms']=getattr(self.args,'query_budget_ms',100)
            cfg['cache']['l3']['max_concurrent_queries']=getattr(self.args,'l3_concurrency',2)
            cfg['cache']['l3']['embedding']['endpoint']=f'http://127.0.0.1:{self.eport}/v1/embeddings'
            cfg['cache']['l3']['reranker']['endpoint']=f'http://127.0.0.1:{self.rport}/rerank'
            cfg['cache']['l3']['vector_store'].update(address=f'http://127.0.0.1:{self.qport}',collection=collection)
            # These isolated localhost dependencies are started without authentication.
            for dependency in ['embedding','reranker','vector_store']:
                cfg['cache']['l3'][dependency]['api_key']=''
            path=self.root/(label+'-'+k+'.yaml');path.write_text(yaml.safe_dump(cfg,allow_unicode=True,sort_keys=False),encoding='utf-8')
            save(self.root/(label+'-'+k+'-config.redacted.json'),redact(cfg))
            cmd=[self.binaries['gateway'],'-config',path,'-routing','round_robin' if k=='baseline' else 'dynamic']
            self.run_checked([str(x) for x in cmd]+['-check-config'],label+'-'+k+'-check')
            p=self.spawn(cmd,label+'-'+k);self.gateways[k]=p
            self.ready(self.urls[k]+'/readyz',p,30)

    def launch(self,settings):
        if settings.get('rps') not in [200,1000,SHOWCASE['rps']] and not (self.args.test_mode and settings.get('rps') in range(1,1001)):raise ValueError('请选择面板提供的RPS档位')
        if not isinstance(settings.get('seconds'),int) or not 5<=settings['seconds']<=60:raise ValueError('时长需为5–60秒')
        if settings.get('workload') not in ['both','exact','semantic']:raise ValueError('未知负载类型')
        with self.lock:
            if not self.state['ready'] or self.state['busy']:raise ValueError('环境未就绪或已有压测在运行')
            self.state.update(busy=True,status='running',settings=settings,error=None)
        threading.Thread(target=self.run_jobs,args=(settings,),daemon=True).start()

    def run_jobs(self,settings):
        modes=['exact','semantic'] if settings['workload']=='both' else [settings['workload']]
        for i,mode in enumerate(modes):
            if self.closed.is_set():return
            current={**settings,'workload':mode}
            with self.lock:self.state['settings']=current
            if not self.campaign(current,final=i==len(modes)-1):return

    def traces(self,folder,settings):
        count=settings['rps']*settings['seconds']
        dataset_size=32*max(1,(count+59999)//60000)
        if self.args.warm_count<dataset_size:raise RuntimeError(f'预热数量需至少覆盖{dataset_size}个不同锚点')
        required=(count+1)//2 if settings['workload']=='semantic' else (count+1)//4 if settings['workload']=='mixed' else 0
        exact_needed=(count+1)//2 if settings['workload']=='exact' else (count+3)//4 if settings['workload']=='mixed' else 0
        bases={'exact':[],'semantic':[],'new':[]}
        anchors={};distinct=set();systems={}
        for mode in ['exact','semantic']:
            path=folder/(mode+'-generated.jsonl')
            generated_count=max(count+max(2048,count//5),count*2) if mode=='semantic' else count+max(2048,count//5)
            cmd=[self.binaries['loadgen'],'-model','mock','-rps',str(settings['rps']),'-duration',str(settings['seconds'])+'s','-warmup','0s',
                '-trace-count',str(generated_count),'-trace-out',path,'-repeat-mode',mode,'-repeat-ratio','0.5','-dataset-size',str(dataset_size),
                '-max-tokens','32','-system-prompt-repeats','40','-prefix-pool','1','-trace-seed','20260919','-out-dir',folder,'-quiet']
            self.run_checked(cmd,folder.name+'-generate-'+mode,folder/('generate-'+mode+'.log'))
            if mode=='semantic' and not required:continue
            with path.open(encoding='utf-8') as source:
                for row in map(json.loads,source):
                    if 'system' in row:row['system']=systems.setdefault(row['system'],row['system'])
                    if mode=='exact':
                        if row['kind']=='repeat':
                            anchors.setdefault(row['prompt'],row)
                            if len(bases['exact'])<exact_needed:bases['exact'].append(row)
                        elif len(bases['new'])<count//2:bases['new'].append(row)
                    elif row['kind']=='repeat' and row['prompt'] not in distinct:
                        distinct.add(row['prompt']);bases['semantic'].append(row)
                        if len(distinct)==required:break
        if len(distinct)<required:raise RuntimeError(f'不同语义改写数量不足：{len(distinct)}/{required}；请缩短测量时长')
        anchors=list(anchors.values())
        if len(anchors)!=dataset_size:raise RuntimeError(f'轨迹未覆盖{dataset_size}个不同锚点')
        if len(bases['new'])<count//2 or len(bases['exact'])<exact_needed:raise RuntimeError('生成的测量请求数量不足')
        counters={'exact':0,'semantic':0,'new':0}
        with (folder/'trace.jsonl').open('w',encoding='utf-8',buffering=1048576) as target:
            for i in range(count):
                kind='new' if i%2 else (settings['workload'] if settings['workload']!='mixed' else ('exact' if i%4==0 else 'semantic'))
                row=copy.deepcopy(bases[kind][counters[kind]]);counters[kind]+=1
                row.update(i=i+1,at_ms=round(i*1000/settings['rps']),warmup=False)
                target.write(json.dumps(row,ensure_ascii=False)+'\n')
        with (folder/'warm.jsonl').open('w',encoding='utf-8') as target:
            for i in range(self.args.warm_count):
                row=copy.deepcopy(anchors[i%len(anchors)]);row.update(i=i+1,at_ms=round(i*1000/100),warmup=True)
                target.write(json.dumps(row,ensure_ascii=False)+'\n')
        return counters

    def calibration(self,folder):
        with (folder/'trace.jsonl').open(encoding='utf-8') as source:
            used={row['prompt'] for row in map(json.loads,source) if row['kind']=='new'}
        rows=[]
        with (folder/'exact-generated.jsonl').open(encoding='utf-8') as source:
            for row in map(json.loads,source):
                if row['kind']=='new' and row['prompt'] not in used:
                    rows.append(copy.deepcopy(row))
                    used.add(row['prompt'])
                    if len(rows)==512:break
        if len(rows)!=512:raise RuntimeError('不同校准请求数量不足')
        for i,row in enumerate(rows):row.update(i=i+1,at_ms=i*10,warmup=True)
        path=folder/'calibrate.jsonl'
        path.write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows),encoding='utf-8')
        return path

    def debug(self,k):
        try:return request(self.urls[k]+'/debug/cache',headers={'Authorization':'Bearer '+self.business})
        except OSError:return None

    def wait_profiles(self,folder):
        expected={json.loads(line)['prompt'] for line in (folder/'warm.jsonl').read_text(encoding='utf-8').splitlines()}
        deadline=time.monotonic()+self.args.profile_settle
        present=set()
        while True:
            result=request(f'http://127.0.0.1:{self.qport}/collections/{self.collections[-1]}/points/scroll',
                {'limit':self.args.warm_count,'with_vector':False,'with_payload':['question','expires_at']},'POST')
            present={p['payload'].get('question') for p in result['result']['points'] if p['payload'].get('expires_at',0)>time.time()}
            if expected<=present and (self.debug('l3') or {}).get('semantic_l3',{}).get('stage1_index',{}).get('entries',0)>=len(expected):break
            if time.monotonic()>=deadline:raise RuntimeError(f'L3预热索引不完整：{len(expected&present)}/{len(expected)}个不同锚点')
            if self.closed.wait(.2):raise RuntimeError('演示已停止')
        save(folder/'warm-index-proof.json',{'expected':len(expected),'present':len(expected&present),'all_present':True})

    def replay(self,k,trace,folder,warm=False):
        prefix='warm' if warm else 'load'
        stream=folder/(prefix+'-live.jsonl')
        cmd=[self.binaries['loadgen'],'-url',self.urls[k],'-key',self.business,'-model','mock','-trace',trace,
            '-trace-timeout','5m','-request-timeout','15s','-concurrency',str(getattr(self.args,'replay_concurrency',2048)),'-connection-warm','32' if warm else str(getattr(self.args,'connection_warm',SHOWCASE.get('connection_warm',512))),
            '-out-dir',folder,'-csv',folder/(prefix+'.csv'),'-live-jsonl',stream,'-label',k,'-quiet']
        if getattr(self.args,'http2',SHOWCASE.get('http2',False)):cmd.append('-http2')
        if SHOWCASE.get('http2_shards',1)>1:cmd.extend(['-http2-shards',str(SHOWCASE['http2_shards'])])
        p=self.spawn(cmd,'-'.join(folder.relative_to(self.root).parts)+'-'+prefix)
        rows=[];pending='';start=time.monotonic();last_update=0
        while not stream.exists():
            if p.poll() is not None:raise RuntimeError('压测器未产生实时样本')
            if self.closed.wait(.05):self.stop_process(p);raise RuntimeError('演示已停止')
        with stream.open(encoding='utf-8') as f:
            while True:
                chunk=f.read()
                lines=(pending+chunk).split('\n');pending=lines.pop()
                rows.extend(live_row(line) for line in lines if line)
                now=time.monotonic()
                if not warm and (now-last_update>=1 or p.poll() is not None):
                    stats=statistics(rows,time.time())
                    elapsed=max(0,time.time()-min(scheduled_epoch(r) for r in rows)) if rows else 0
                    self.publish(k,stats,elapsed,self.debug(k))
                    last_update=now
                if p.poll() is not None:
                    # Drain once more after process exit: the prior read can race
                    # the final write. The stream must be complete, not sampled.
                    lines=(pending+f.read()).split('\n');pending=lines.pop()
                    rows.extend(live_row(line) for line in lines if line)
                    if pending:raise RuntimeError('实时样本末尾不完整')
                    break
                if self.closed.wait(.1):self.stop_process(p);raise RuntimeError('演示已停止')
                if self.gateways[k].poll() is not None: self.stop_process(p);raise RuntimeError('网关退出')
        if p.returncode!=0:raise RuntimeError('压测器退出非0；检查本轮日志')
        # JSONL is observational. Independently verify against canonical CSV.
        with (folder/(prefix+'.csv')).open(encoding='utf-8-sig',newline='') as file:
            canonical=list(csv.DictReader(file))
        if len(rows)!=len(canonical) or {r['trace_index'] for r in rows}!={int(r['trace_index']) for r in canonical}:raise RuntimeError('实时样本与原始CSV不一致')
        indexed={int(r['trace_index']):r for r in canonical}
        for row in rows:
            reference=indexed[row['trace_index']]
            if row['status']!=int(reference['status_code']) or row['cache_status']!=reference['cache_status'] or row['output_units']!=int(reference['completion_tokens']):raise RuntimeError('实时元数据与CSV不一致')
        return rows

    def publish(self,k,stats,elapsed,debug):
        with self.lock:
            face=self.state['variants'][k]
            face.update(metrics=stats,debug=debug,elapsed=elapsed,updated_at=time.time())
            face['series'].append({'second':round(elapsed,2),'ttft':stats.get('window_ttft'),'tpot':stats.get('window_tpot'),'qps':stats.get('qps')})
            self.state['updated_at']=time.time()

    def campaign(self,settings,final=True):
        try:
            profile=getattr(self.args,'tuning_profiles',{}).get(str(settings['rps']))
            if profile:
                self.args.model_threads,self.args.l3_concurrency,self.args.query_budget_ms=profile['threads'],profile['concurrency'],profile['budget']
                with self.lock:self.state['l3_settings']={'model_threads':profile['threads'],'concurrency':profile['concurrency'],'vector_search_concurrency':self.cfg['cache']['l3']['vector_store'].get('search_concurrency',0),'query_budget_ms':profile['budget']}
            with self.lock:
                self.state['round']+=1
                index=self.state['round']
                self.state['variants']={k:{'name':name,'status':'pending','metrics':None,'series':[],'debug':None} for k,name in SIDES}
            folder=self.root/f'round-{index:02d}';folder.mkdir()
            self.event(('50%精确重复' if settings['workload']=='exact' else '50%语义改写')+'：生成固定轨迹，重建隔离缓存')
            for p in self.gateways.values():self.stop_process(p)
            if index>1 or profile:self.start_models(f'round-{index}')
            self.start_gateways(f'round_{index}')
            counters=self.traces(folder,settings)
            calib=self.calibration(folder)
            with (folder/'trace.jsonl').open('rb') as trace_stream:
                trace_digest=hashlib.file_digest(trace_stream,'sha256').hexdigest()
            plan={'settings':settings,'cohorts':counters,'warm_count':self.args.warm_count,'nodes_per_variant':self.args.nodes,
                'order':[k for k,_ in SIDES] if index%2 else [k for k,_ in reversed(SIDES)],
                'trace_sha256':trace_digest,
                'binaries':{k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in self.binaries.items()},
                'upstream_pool':copy.deepcopy(self.cfg.get('upstream',{})),
                'release_completed_gateways':True,
                'go_procs':self.env.get('GOMAXPROCS','inherited'),
                'loadgen_go_procs':SHOWCASE.get('loadgen_go_procs') or self.env.get('GOMAXPROCS','inherited'),
                'go_experiment':self.env.get('GOEXPERIMENT','toolchain_default'),
                'routing_weights':self.cfg['routing']['weights'],
                'prediction_guard':self.cfg['routing']['prediction_guard'],
                'connection_warm':getattr(self.args,'connection_warm',SHOWCASE.get('connection_warm',512)),
                'request_log_level':getattr(self.args,'log_level',SHOWCASE.get('log_level','warn')),
                'http2':getattr(self.args,'http2',SHOWCASE.get('http2',False)),
                'upstream_http2':self.cfg.get('upstream',{}).get('unencrypted_http2',False),
                'http2_max_streams':self.cfg['server'].get('http2_max_concurrent_streams',0),
                'http2_shards':SHOWCASE.get('http2_shards',1),
                'loadgen_priority':getattr(self.args,'loadgen_priority',SHOWCASE.get('loadgen_priority','normal')),
                'routing_queue':self.cfg['routing'].get('queue',{}),
                'model_threads':self.args.model_threads,'config_source':str(self.args.config.relative_to(REPO)),
                'model_runtime':self.model_runtime,
                'l3_concurrency':getattr(self.args,'l3_concurrency',2),'query_budget_ms':getattr(self.args,'query_budget_ms',100),
                'vector_search_concurrency':self.cfg['cache']['l3']['vector_store'].get('search_concurrency',0),
                'replay_concurrency':self.args.replay_concurrency,'calibration_count':512,'settle_seconds':6,
                'dataset_size':32*max(1,(settings['rps']*settings['seconds']+59999)//60000),
                'routing_concurrency':self.cfg['routing']['max_concurrency_per_instance'],
                'qdrant_search_threads':getattr(self.args,'qdrant_search_threads',4),
                'index_refresh_ms':self.cfg['cache']['l3'].get('stage1',{}).get('index_refresh_ms',0),
                'local_budget_ms':(self.cfg['cache']['l3'].get('stage1',{}).get('local_budget_us',0) or 2000)/1000,
                'unit':'mock_output_work_unit','observation':'live-jsonl enabled; demonstration, not a certified performance benchmark'}
            save(folder/'plan.json',plan)
            for k in plan['order']:
                case=folder/k;case.mkdir()
                with self.lock:self.state['active']=k;self.state['variants'][k]['status']='warming'
                self.event(self.state['variants'][k]['name']+'：真实回源预热，不计入成绩')
                for port in self.ports[k]:request(f'http://127.0.0.1:{port}/admin/reset',method='POST')
                rows=self.replay(k,folder/'warm.jsonl',case,True)
                if any(r['failed'] for r in rows):raise RuntimeError('预热存在失败，本轮不作为有效对照')
                if k=='l3':
                    self.wait_profiles(folder)
                self.event(self.state['variants'][k]['name']+'：校准路由并等待后台写入结束，不计入成绩')
                calibrate_folder=case/'calibration';calibrate_folder.mkdir()
                if any(row['failed'] for row in self.replay(k,calib,calibrate_folder,True)):raise RuntimeError('路由校准存在失败')
                if self.closed.wait(6):raise RuntimeError('演示已停止')
                with self.lock:self.state['variants'][k]['status']='running'
                self.event(self.state['variants'][k]['name']+'：原生压测器正在发送真实并发请求')
                rows=self.replay(k,folder/'trace.jsonl',case)
                stats=statistics(rows,now=max(finished_epoch(r) for r in rows),elapsed=settings['seconds'])
                manifest=json.loads((case/'load.csv.manifest.json').read_text(encoding='utf-8'))
                stats['input_hash']=manifest['replayed_records_sha256']
                with (case/'warm.csv').open(encoding='utf-8-sig',newline='') as f:
                    anchors={}
                    for row in csv.DictReader(f):anchors.setdefault(row['intent_id'],set()).add(row['answer_fingerprint'])
                with (case/'load.csv').open(encoding='utf-8-sig',newline='') as f:
                    hits=[row for row in csv.DictReader(f) if row['cache_layer']=='L3' and row['cache_status']=='HIT']
                stats['l3_checked_hits']=len(hits)
                stats['l3_answer_mismatches']=sum(row['answer_fingerprint'] not in anchors.get(row['intent_id'],set()) for row in hits)
                stats['valid']=stats['errors']==0 and stats['measured']==settings['rps']*settings['seconds'] and stats['new_cache_hits']==0 and stats['output_invalid']==0 and stats['ttft_samples']==stats['success'] and stats['tpot_samples']==counters['new']
                stats['valid']=stats['valid'] and stats['l3_answer_mismatches']==0
                stats['valid']=stats['valid'] and stats['dispatch_lag_p99']<=10
                if k=='l3' and settings['workload']=='semantic':
                    stats['valid']=stats['valid'] and stats['semantic_repeat_hits']==stats['semantic_repeat_requests']==counters['semantic']
                debug=self.debug(k)
                with self.lock:self.state['variants'][k].update(status='done',metrics=stats,debug=debug)
                save(case/'live-summary.json',stats)
                # Finished controls must not retain thousands of idle sockets
                # and Windows threads while the next side is measured.
                self.stop_process(self.gateways[k])
            if not self.args.exit_after_run:
                for k,_ in SIDES:
                    path=self.root/(f'round_{index}-'+k+'.yaml')
                    p=self.spawn([self.binaries['gateway'],'-config',path,'-routing','round_robin' if k=='baseline' else 'dynamic'],f'round_{index}-'+k+'-resume')
                    self.gateways[k]=p
                    self.ready(self.urls[k]+'/readyz',p,30)
            snap=self.snapshot()
            hashes={v['metrics']['input_hash'] for v in snap['variants'].values()}
            valid=len(hashes)==1 and all(v['metrics']['valid'] for v in snap['variants'].values())
            self.latest[settings['workload']]=folder
            with self.lock:
                self.state['results'][settings['workload']]={'settings':copy.deepcopy(settings),'variants':copy.deepcopy(self.state['variants']),'round':index,'valid':valid,'updated_at':self.state['updated_at'],'status':'done'}
                self.state.update(busy=not final,status='done' if final else 'running',active=None,valid=valid)
            self.event('本版本三组对照完成，可切换查看与导出'+('；继续另一版本' if not final else '')+('' if valid else '；存在有效性异常'))
            save(folder/'snapshot.json',self.snapshot());save(self.root/'latest.json',self.snapshot())
            if self.args.exit_after_run and final:self.closed.set()
            return True
        except Exception as e:
            with self.lock:self.state.update(status='failed',busy=False,error=str(e))
            self.event(str(e))
            save(self.root/'latest.json',self.snapshot())
            if self.args.exit_after_run:self.closed.set()
            return False

    def export(self,mode=None):
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('snapshot.json',json.dumps(self.snapshot(),ensure_ascii=False,indent=2))
            for file in self.root.glob('*config.redacted.json'):z.write(file,file.name)
            z.write(self.root/'backend-parameters.json','backend-parameters.json')
            folders=self.latest if mode is None else {mode:self.latest[mode]}
            for key,folder in folders.items():
                for file in folder.rglob('*'):
                    if file.is_file() and file.suffix in ['.csv','.json','.jsonl']:z.write(file,key+'/'+str(file.relative_to(folder)).replace('\\','/'))
        return data.getvalue()

    def cleanup(self):
        self.closed.set()
        # Wait for an in-flight spawn to register its owned handle before cleanup.
        with self.lock:
            gateways=list(self.gateways.values())
            procs=list(self.procs)
        # Only handles created by this invocation are stopped.
        for p in gateways:self.stop_process(p)
        failures=[]
        for name in self.collections:
            try:request(f'http://127.0.0.1:{self.qport}/collections/{name}',method='DELETE')
            except Exception as e:failures.append({'collection':name,'error':str(e)})
        for p in reversed(procs):self.stop_process(p)
        save(self.root/'cleanup.json',{'owned_processes':[{'pid':p.pid,'exit_code':p.poll()} for p in procs],'collection_errors':failures})


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass

    def send(self,value,status=200,kind='application/json; charset=utf-8'):
        body=json.dumps(value,ensure_ascii=False).encode() if not isinstance(value,bytes) else value
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers()
        try:self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError):pass

    def do_GET(self):
        demo=self.server.demo
        if self.path=='/api/state':return self.send(demo.snapshot())
        if urllib.parse.urlsplit(self.path).path=='/api/export':
            mode=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('workload',[None])[0]
            if mode is not None and mode not in ['exact','semantic']:return self.send({'error':'未知版本'},400)
            if not demo.latest or (mode and mode not in demo.latest):return self.send({'error':'此版本尚无完成的对照数据'},409)
            return self.send(demo.export(mode),kind='application/zip')
        if self.path=='/api/source':
            from package_source import build_package
            return self.send(build_package(REPO),kind='application/zip')
        name={'/':'index.html','/app.js':'app.js','/browser.js':'browser.js','/style.css':'style.css'}.get(self.path)
        if name:return self.send((HERE/name).read_bytes(),kind={'index.html':'text/html; charset=utf-8','app.js':'text/javascript; charset=utf-8','browser.js':'text/javascript; charset=utf-8','style.css':'text/css; charset=utf-8'}[name])
        self.send({'error':'不存在的页面'},404)

    def do_POST(self):
        demo=self.server.demo
        origin=self.headers.get('Origin')
        if origin and origin!=f'http://127.0.0.1:{demo.args.port}':return self.send({'error':'仅允许本页面操作'},403)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=65536:raise ValueError('请求大小不合法')
            body=json.loads(self.rfile.read(size))
            if not isinstance(body,dict):raise ValueError('请求需为JSON对象')
            if self.path=='/api/browser/heartbeat':return self.send({'accepted':demo.browser.heartbeat(body.get('client_id')),**demo.browser.settings})
            if self.path=='/api/browser/close':demo.browser.leave(body.get('client_id'));return self.send({'accepted':True})
            if self.path=='/api/run':demo.launch(body);return self.send({'accepted':True},202)
            if self.path=='/api/shutdown':demo.closed.set();return self.send({'stopped':True})
            if self.path=='/api/invoke':
                with demo.lock:
                    if not demo.state['ready'] or demo.state['busy']:return self.send({'error':'压测期间请等待完成后调用API'},409)
                k=body.get('variant');prompt=body.get('prompt','')
                if k not in demo.urls or not isinstance(prompt,str) or not 1<=len(prompt)<=4000:raise ValueError('参数不合法')
                req=urllib.request.Request(demo.urls[k]+'/v1/chat/completions',data=json.dumps({'model':'mock','messages':[{'role':'user','content':prompt}],'max_tokens':32,'temperature':0,'stream':True}).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+demo.business})
                with urllib.request.urlopen(req,timeout=20) as r:
                    self.send_response(200);self.send_header('Content-Type','text/event-stream; charset=utf-8');self.send_header('Cache-Control','no-store')
                    for key in ['X-Cache-Status','X-Cache-Layer','X-Backend-Id']:self.send_header(key,r.headers.get(key,''))
                    self.end_headers()
                    for line in r:self.wfile.write(line);self.wfile.flush()
                return
            self.send({'error':'不存在的操作'},404)
        except (ValueError,KeyError) as e:self.send({'error':str(e)},400)
        except (BrokenPipeError,ConnectionResetError):pass
        except OSError:self.send({'error':'本地服务请求失败；请检查运行日志'},502)


class DemoHTTPServer(ThreadingHTTPServer):
    allow_reuse_address=False

    def server_bind(self):
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()


def bind_server(args):
    # A full 16-node demo fits inside each 200-port block.
    for base in range(args.port,65001,200):
        ports=[base+1,base+2,base+3,base+10,base+11,base+12,base+13]
        ports.extend(range(base+100,base+100+3*args.nodes))
        try:
            with ExitStack() as probes:
                for port in ports:
                    probe=probes.enter_context(socket.socket())
                    if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
                        probe.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
                    probe.bind(('127.0.0.1',port))
                server=DemoHTTPServer(('127.0.0.1',base),Handler)
            args.port=base
            return server
        except OSError as error:
            if error.errno not in [errno.EADDRINUSE,errno.EACCES] and getattr(error,'winerror',None) not in [10048,10013]:raise
    raise OSError('没有可用的演示端口组；请用 --port 指定其他起始端口')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=23880)
    parser.add_argument('--rps',type=int,default=SHOWCASE['rps'])
    parser.add_argument('--seconds',type=int,default=SHOWCASE['seconds'])
    parser.add_argument('--workload',choices=['both','exact','semantic'],default=SHOWCASE['workload'])
    parser.add_argument('--nodes',type=int,default=16)
    parser.add_argument('--warm-count',type=int,default=1600)
    parser.add_argument('--profile-settle',type=int,default=30)
    parser.add_argument('--model-threads',type=int,default=min(12,os.cpu_count() or 4))
    parser.add_argument('--model-device',choices=['auto','cpu','cuda'],default='auto',help='auto prefers the optional llamacpp-cuda runtime and falls back to CPU')
    parser.add_argument('--l3-concurrency',type=int,choices=[1,2,4],default=SHOWCASE.get('l3_concurrency',2))
    parser.add_argument('--query-budget-ms',type=int,choices=[50,75,100,200,400,1000],default=SHOWCASE.get('query_budget_ms',75))
    parser.add_argument('--vector-search-concurrency',type=int,default=SHOWCASE['vector_search_concurrency'])
    parser.add_argument('--replay-concurrency',type=int,default=SHOWCASE['replay_concurrency'])
    parser.add_argument('--go-procs',type=int,choices=range(65),default=SHOWCASE.get('go_procs',0),help='Go runtime parallelism; 0 inherits the environment')
    parser.add_argument('--connection-warm',type=int,choices=range(4097),default=SHOWCASE.get('connection_warm',512),help='measurement HTTP connections prepared before the replay clock')
    parser.add_argument('--log-level',choices=['debug','info','warn','error'],default=SHOWCASE.get('log_level','warn'))
    parser.add_argument('--http2',action=argparse.BooleanOptionalAction,default=SHOWCASE.get('http2',False))
    parser.add_argument('--loadgen-priority',choices=['normal','above-normal'],default=SHOWCASE.get('loadgen_priority','normal'))
    parser.add_argument('--qdrant-search-threads',type=int,default=SHOWCASE.get('qdrant_search_threads',4))
    parser.add_argument('--routing-concurrency',type=int,default=SHOWCASE.get('routing_concurrency',40))
    parser.add_argument('--index-refresh-ms',type=int,default=SHOWCASE.get('index_refresh_ms'))
    parser.add_argument('--local-budget-ms',type=int,choices=range(51),default=SHOWCASE.get('local_budget_ms'))
    parser.add_argument('--binaries-dir',type=Path)
    parser.add_argument('--tuning-profile',type=Path)
    parser.add_argument('--go',default=os.environ.get('MAAS_GATEWAY_GO_BIN'))
    parser.add_argument('--config',type=Path,default=REPO/'config/config.5000-exact.yaml')
    parser.add_argument('--l3-tools',type=Path,default=REPO.parent/'tools/l3')
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--browser-timeout',type=float,default=120)
    parser.add_argument('--browser-close-grace',type=float,default=5)
    parser.add_argument('--no-auto-run',action='store_true')
    parser.add_argument('--exit-after-run',action='store_true')
    parser.add_argument('--test-mode',action='store_true',help='允许1..1000RPS窄范围冒烟，不作为正式收益验收')
    args=parser.parse_args()
    if args.vector_search_concurrency is not None and not 0<=args.vector_search_concurrency<=64:parser.error('向量检索并发超出范围')
    if not (0<args.browser_timeout<=3600 and 0<args.browser_close_grace<=60):parser.error('浏览器清理参数超出范围')
    if not (1024<=args.port<=65000 and 1<=args.nodes<=16 and 32<=args.warm_count<=1600 and 1<=args.model_threads<=64 and 0<=args.profile_settle<=30 and 5<=args.seconds<=60):parser.error('演示参数超出范围')
    if args.rps not in [200,1000,SHOWCASE['rps']] and not (args.test_mode and 1<=args.rps<=1000):parser.error('请选择面板提供的RPS档位')
    if not 512<=args.replay_concurrency<=16384:parser.error('压测并发超出范围')
    if not (1<=args.qdrant_search_threads<=64 and 1<=args.routing_concurrency<=1024):parser.error('检索线程或准入上限超出范围')
    if args.index_refresh_ms is not None and not 0<=args.index_refresh_ms<=3600000:parser.error('索引刷新窗口超出范围')
    args.config=(args.config if args.config.is_absolute() else REPO/args.config).resolve()
    if not args.config.is_relative_to(REPO):parser.error('配置需位于项目根目录内')
    args.l3_tools=args.l3_tools if args.l3_tools.is_absolute() else REPO/args.l3_tools
    if args.binaries_dir:args.binaries_dir=(args.binaries_dir if args.binaries_dir.is_absolute() else REPO/args.binaries_dir).resolve()
    args.tuning_profiles={}
    if args.tuning_profile:
        args.tuning_profile=(args.tuning_profile if args.tuning_profile.is_absolute() else REPO/args.tuning_profile).resolve()
        args.tuning_profiles=json.loads(args.tuning_profile.read_text(encoding='utf-8'))
        for profile in args.tuning_profiles.values():
            if not (1<=profile['threads']<=64 and profile['concurrency'] in [1,2,4] and profile['budget'] in [50,75,100,200]):parser.error('非法调参配置')
        initial=args.tuning_profiles.get(str(args.rps))
        if initial:args.model_threads,args.l3_concurrency,args.query_budget_ms=initial['threads'],initial['concurrency'],initial['budget']
    requested_port=args.port
    server=bind_server(args)
    try:demo=Demo(args)
    except BaseException:server.server_close();raise
    server.demo=demo
    threading.Thread(target=server.serve_forever,daemon=True).start()
    url=f'http://127.0.0.1:{args.port}'
    if args.port!=requested_port:print(f'原端口组 {requested_port} 被占用，已自动切换到 {args.port}。',flush=True)
    print('实时演示：'+url+'\n运行文件：'+str(demo.root)+'\n关闭最后一个演示页自动清理后台；也可按 Ctrl+C 或页面“结束演示”。',flush=True)
    if not args.no_browser:webbrowser.open(url)
    threading.Thread(target=demo.prepare,daemon=True).start()
    try:
        while not demo.closed.wait(.5):
            if demo.browser.close_if_idle():demo.event('演示页已全部关闭，正在清理后台')
    except KeyboardInterrupt:pass
    finally:
        demo.cleanup();server.shutdown();server.server_close()

if __name__=='__main__':main()
