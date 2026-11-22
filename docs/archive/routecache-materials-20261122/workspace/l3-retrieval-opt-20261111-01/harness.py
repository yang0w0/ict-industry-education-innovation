"""Native seeding and frozen-bank HTTP evaluation for isolated test collections."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
import threading
import time
import httpx

OUT=Path(__file__).resolve().parent
ROOT=OUT.parent/'routecache-final-engineering-20261106'
spec=importlib.util.spec_from_file_location('owned',ROOT/'deploy/final/local_stack.py')
owned=importlib.util.module_from_spec(spec);spec.loader.exec_module(owned)
Q='http://127.0.0.1:28333'
BASE='http://127.0.0.1:28090'
KEY='sk-opt-test-main';OTHER='sk-opt-test-other';MODEL='test-retrieval-opt'

def save(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
def lines(path):return [json.loads(line) for line in path.open(encoding='utf-8') if line.strip()]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def qrequest(method,path,data=None,timeout=60):
    with httpx.Client(trust_env=False,timeout=timeout) as client:
        response=client.request(method,Q+path,json=data);response.raise_for_status();return response.json()

def configuration(collection,readonly=False,**overrides):
    cfg=json.loads((OUT.parent/'aiperf-4mock-5050-c64-20261111-02/config.json').read_text(encoding='utf-8'))
    cfg['server']['listen']='127.0.0.1:28090'
    cfg['auth']=dict(api_keys=[KEY,OTHER],admin_api_keys=['sk-opt-test-admin'],allow_anonymous=False,
        allow_admin_with_api_key=False,key_tenants={KEY:'test-retrieval',OTHER:'test-retrieval-other'})
    cfg['models']=[dict(name=name,backend_model=MODEL,cache_revision='opt-r1',max_context=32768,
        endpoints=[dict(id='opt-origin-'+str(i),url='http://127.0.0.1:29101',weight=1)])
        for i,name in enumerate((MODEL,'test-retrieval-other'))]
    cfg['collector']['metrics_label_filters']=['model_name='+MODEL]
    cfg['collector']['metrics_interval_ms']=3000
    cfg['routing']['log_decisions']=False
    cfg['cache']['read_only']=readonly
    l3=cfg['cache']['l3']
    l3['knowledge_revision']='opt-corpus-v1'
    l3['max_entries']=50000;l3['ttl_seconds']=2592000;l3['profile_queue_capacity']=1024
    l3['embedding']['endpoint']='http://127.0.0.1:28181/v1/embeddings'
    l3['reranker']['endpoint']='http://127.0.0.1:28182/rerank'
    l3['vector_store'].update(address=Q,collection=collection,search_concurrency=32)
    l3['stage1'].update(index_refresh_ms=15000,index_max_entries=50000)
    l3.update(max_concurrent_queries=4,acquire_timeout_ms=2,query_budget_ms=1000,sync_budget_ms=1000)
    for path,value in overrides.items():
        obj=l3;keys=path.split('.')
        for key in keys[:-1]:obj=obj.setdefault(key,{})
        obj[keys[-1]]=value
    return cfg

class Gateway:
    def __init__(self,name,cfg,executable=None,diagnostics=False,extra_args=None):
        self.folder=OUT/name;self.folder.mkdir(parents=True,exist_ok=False)
        self.config=cfg;save(self.folder/'config.json',cfg)
        env=os.environ.copy();env.update(MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='1',
            MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS='1' if diagnostics else '0',GOMAXPROCS='4')
        self.log=(self.folder/'gateway.log').open('xb')
        command=[str(executable or OUT/'bin/candidate-gateway.exe'),'-config',str(self.folder/'config.json'),'-semantic-shutdown-drain','8s']
        command.extend(extra_args or [])
        self.proc=subprocess.Popen(command,cwd=self.folder,env=env,stdin=subprocess.DEVNULL,
            stdout=self.log,stderr=subprocess.STDOUT,**owned.hidden_console())
        save(self.folder/'started.json',dict(pid=self.proc.pid,command=command,executable_sha256=sha(Path(command[0]))))
        self.client=httpx.Client(trust_env=False,timeout=120,limits=httpx.Limits(max_connections=80,max_keepalive_connections=80))
        deadline=time.monotonic()+90
        while time.monotonic()<deadline:
            if self.proc.poll() is not None:raise RuntimeError(f'gateway exited {self.proc.returncode}: {self.folder}')
            try:
                if self.client.get(BASE+'/readyz').status_code==200:return
            except httpx.HTTPError:pass
            time.sleep(.2)
        raise TimeoutError('gateway startup')
    def stats(self):
        response=self.client.get(BASE+'/debug/cache',headers={'Authorization':'Bearer '+KEY});response.raise_for_status();return response.json()
    def wait_index(self,expected,timeout=90):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            value=self.stats()['semantic_l3'].get('stage1_index',{})
            if value.get('ready') and value.get('entries',0)>=expected:
                save(self.folder/'index-ready.json',value);return value
            time.sleep(.2)
        raise TimeoutError('complete metadata index not ready: '+str(value))
    def close(self):
        self.client.close();forced=False
        if self.proc.poll() is None:
            code=owned.interrupt_owned_console(self.proc.pid)
            try:self.proc.wait(timeout=18)
            except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait(timeout=5);forced=True
        else:code=None
        self.log.close();save(self.folder/'closed.json',dict(pid=self.proc.pid,exit_code=self.proc.returncode,forced=forced,interrupt_helper_exit=code))
    def __enter__(self):return self
    def __exit__(self,*args):self.close()

def create_collection(name,indexed=False):
    assert name.startswith('opt_')
    cfg=dict(vectors=dict(size=512,distance='Cosine',on_disk=False),shard_number=1,
        hnsw_config=dict(m=16,ef_construct=100,full_scan_threshold=10 if indexed else 10000,on_disk=False),
        optimizers_config=dict(default_segment_number=1,indexing_threshold=256 if indexed else 10000))
    result=qrequest('PUT','/collections/'+name,cfg)
    save(OUT/(name+'-create.json'),dict(request=cfg,response=result))

def scroll(name,with_vector=True):
    offset=None;result=[]
    while True:
        data=dict(limit=256,with_payload=True,with_vector=with_vector)
        if offset is not None:data['offset']=offset
        page=qrequest('POST',f'/collections/{name}/points/scroll',data)['result']
        result.extend(page['points']);offset=page.get('next_page_offset')
        if offset is None:return result

def count(name):return qrequest('POST',f'/collections/{name}/points/count',dict(exact=True))['result']['count']

def import_native(name,corpus,case,executable=None):
    rows=lines(corpus/'anchors.jsonl');create_collection(name)
    cfg=configuration(name)
    if executable:cfg['cache'].pop('read_only',None)
    started=time.monotonic()
    with Gateway(case,cfg,executable=executable) as gateway:
        initial=gateway.stats()['semantic_l3']['stores']
        for start in range(0,len(rows),64):
            batch=rows[start:start+64]
            for row in batch:
                response=gateway.client.post(BASE+'/__test/cache/seed',json=row['seed_fixture'],headers={'Authorization':'Bearer '+KEY})
                response.raise_for_status()
            expected=initial+start+len(batch);deadline=time.monotonic()+120
            while time.monotonic()<deadline:
                stats=gateway.stats()['semantic_l3']
                if stats['failures'] or stats['dropped_profiles']:raise RuntimeError('native import failure/drop: '+str(stats))
                if stats['stores']>=expected:break
                time.sleep(.1)
            else:raise TimeoutError('native profile queue did not persist batch')
            if start%1024==0:print(f'import {name}: {start+len(batch)}/{len(rows)}',flush=True)
        save(gateway.folder/'stats-after.json',gateway.stats())
    points=scroll(name);by_question={point['payload']['question']:point for point in points}
    assert len(points)==len(rows) and len(by_question)==len(rows),(len(points),len(rows))
    expected={row['prompt']:row for row in rows};vector_hashes=Counter()
    for question,point in by_question.items():
        assert question in expected
        vector=point['vector'];assert len(vector)==512 and all(math.isfinite(v) for v in vector)
        vector_hashes[hashlib.sha256(json.dumps(vector,separators=(',',':')).encode()).hexdigest()]+=1
    save(OUT/(name+'-points.json'),points)
    audit=dict(collection=name,native_points=len(points),expected=len(rows),vector_dimensions=512,
        unique_real_vectors=len(vector_hashes),max_duplicate_vector_count=max(vector_hashes.values()),
        original_questions_sha256=hashlib.sha256('\n'.join(sorted(by_question)).encode()).hexdigest(),
        source_sha256=sha(corpus/'anchors.jsonl'),elapsed_seconds=time.monotonic()-started)
    save(OUT/(name+'-import-audit.json'),audit);print('import audited '+name,flush=True)
    return points

def stats(values):
    values=sorted(value for value in values if value is not None and math.isfinite(value))
    if not values:return dict(n=0,avg=None,p50=None,p95=None,p99=None,max=None)
    return dict(n=len(values),avg=sum(values)/len(values),max=values[-1],
        **{f'p{p}':values[max(0,math.ceil(len(values)*p/100)-1)] for p in (50,95,99)})

def evaluate(gateway,rows,concurrency=16):
    revisions={model['name']:model['cache_revision'] for model in gateway.config['models']}
    for row in rows:
        required=row.get('required_runtime_model_revision')
        if required and revisions.get(row['request']['model'])!=required:
            raise ValueError('revision fence requires independent runtime configuration: '+row['record_id'])
    lock=threading.Lock();inflight=0;peak=0
    def one(row):
        nonlocal inflight,peak
        key=OTHER if row.get('tenant_id')=='test-retrieval-other' else KEY
        with lock:inflight+=1;peak=max(peak,inflight)
        began=time.monotonic_ns()
        try:
            response=gateway.client.post(BASE+'/v1/chat/completions',json=row['request'],
                headers={'Authorization':'Bearer '+key,'X-Request-Id':'opt-'+row['record_id']})
        finally:
            with lock:inflight-=1
        elapsed=(time.monotonic_ns()-began)/1e6
        content=[];done=False
        if response.status_code==200:
            for line in response.text.splitlines():
                if not line.startswith('data:'):continue
                raw=line[5:].strip()
                if raw=='[DONE]':done=True;continue
                try:body=json.loads(raw)
                except ValueError:continue
                for choice in body.get('choices') or []:
                    text=(choice.get('delta') or {}).get('content')
                    if isinstance(text,str):content.append(text)
        answer=''.join(content);hit=response.headers.get('x-cache-status')=='HIT'
        try:l3_ms=float(response.headers['x-semantic-query-ms'])
        except (KeyError,TypeError,ValueError):l3_ms=None
        if l3_ms is not None and (not math.isfinite(l3_ms) or l3_ms<0):l3_ms=None
        success=response.status_code==200 and done
        correct=success and hit and response.headers.get('x-cache-layer')=='L3' and answer==row['expected_answer'] and row.get('kind')!='fence'
        wrong=hit and (answer!=row['expected_answer'] or row.get('kind')=='fence')
        return dict(record_id=row['record_id'],family=row['family'],kind=row['kind'],expected_hit=row.get('expected_l3_hit',False),
            http_status=response.status_code,complete=success,cache_status=response.headers.get('x-cache-status'),
            cache_layer=response.headers.get('x-cache-layer'),hit=hit,correct_hit=correct,wrong_hit=wrong,
            unexpected_correct_reuse=correct and not row.get('expected_l3_hit',False),answer=answer,
            expected_answer=row['expected_answer'],e2e_ms=elapsed,l3_ms=l3_ms,l3_timing_valid=l3_ms is not None,
            request_id=response.headers.get('x-request-id'))
    with ThreadPoolExecutor(max_workers=concurrency) as pool:result=list(pool.map(one,rows))
    groups={}
    for name in sorted({row['family'] for row in result}|{'ALL'}):
        selected=result if name=='ALL' else [row for row in result if row['family']==name]
        positive=[row for row in selected if row['expected_hit']]
        groups[name]=dict(requests=len(selected),positives=len(positive),correct_hits=sum(row['correct_hit'] for row in positive),
            positive_hit_rate=sum(row['correct_hit'] for row in positive)/len(positive) if positive else None,
            wrong_hits=sum(row['wrong_hit'] for row in selected),errors=sum(not row['complete'] for row in selected),
            cache_paths=dict(Counter((str(row['cache_status'])+'/'+str(row['cache_layer'])) for row in selected)),
            l3_ms=stats([row['l3_ms'] for row in selected]),positive_l3_ms=stats([row['l3_ms'] for row in positive]),
            positive_l3_timing_coverage=sum(row['l3_timing_valid'] for row in positive)/len(positive) if positive else None,
            correct_hit_l3_ms=stats([row['l3_ms'] for row in selected if row['correct_hit']]),
            e2e_ms=stats([row['e2e_ms'] for row in selected]))
    return dict(concurrency=concurrency,client_http_inflight_peak=peak,groups=groups,requests=result)
