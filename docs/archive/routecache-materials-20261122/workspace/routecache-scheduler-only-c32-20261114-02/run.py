import collections,json,shutil,socket,sys,time,traceback
from pathlib import Path
R=Path(__file__).resolve().parent;TEAM=R.parent/'routecache-supervisor-20261114-01';H=R/'harness';sys.path.insert(0,str(H))
import base as c
import capacity
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def save(n,x):
 p=R/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
c.AS=TEAM/'member-validation/attempt-02';c.NATIVE=TEAM/'member-validation/realism-int4-validation';c.TEAM=TEAM
origsetup=c.setup;origclose=c.close;monitors={}
def setup(name,cfg,cache):
 p=origsetup(name,cfg,cache);monitors[str(p['a'])]=capacity.Monitor(p['a']);return p
def close(p,state):
 m=monitors.pop(str(p['a']),None)
 if m:m.close()
 return origclose(p,state)
def preflight():
 root=R/'preflight';root.mkdir();env={k:v for k,v in c.os.environ.items() if not k.upper().startswith(('QDRANT__','LLAMA_ARG_','MAAS_GATEWAY_'))};env.update(GOMAXPROCS='2',TEMP=str(root),TMP=str(root))
 checks=[]
 for name,args in [('gateway-dynamic',[str(R/'bin/gateway-observe.exe'),'-config',str(R/'config.json'),'-routing','dynamic','-check-config']),('gateway-round-robin',[str(R/'bin/gateway-observe.exe'),'-config',str(R/'config.json'),'-routing','round_robin','-check-config']),('profile',[str(R/'bin/shared-gpu-trace.exe'),'-profile',str(H/'profile/qwen38-27b-2xa100-int4.json'),'-mode','check','-allow-estimated'])]:
  with (root/(name+'.log')).open('xb') as log:
   owned=c.Owned(args,root,env,log,console=True)
   try:owned.wait(45)
   finally:closure=owned.close()
  checks.append(dict(name=name,args=args,closure=closure));save('preflight/result.json',checks)
  assert closure['exit_code']==0 and not closure['forced'] and closure['job_after']['active_processes']==0,name
 print('CONFIG_AND_PROFILE_PREFLIGHT_PASS',flush=True)
def audit(root,side,inputs,labels):
 rows=[json.loads(l) for l in (root/'raw/requests.jsonl').read_text('utf-8').splitlines()]
 stages=c.stages(root);index=collections.defaultdict(list)
 for v in stages:index[v['request_id']].append(v)
 primes=read(root/'raw/primes.json');assert len(primes)==4
 ids=set();joined=[]
 for row,business in [(v,True) for v in rows]+[(v,False) for v in primes]:
  i=row['sequence'];payload=c.model_payload(inputs[i]['payload'],side) if business else row['sent_payload']
  assert row['sent_payload']==payload
  c.audit(row,labels[i] if business else None,payload,side)
  assert row['success'] and not row['reused'] and row['completion_units']==128
  hd={k.lower():v for k,v in row['headers'].items()};rid=hd.get('x-request-id');assert rid and rid not in ids;ids.add(rid)
  ss=index[rid];assert len(ss)==1 and ss[0]['status']=='completed' and ss[0]['output_work_units']==128
  assert hd.get('x-cache-layer') not in ('L1','L2','L3')
  if side=='D':assert rid==row['request_id'] and ss[0]['backend_id']==f'mock-{i%4+1}'
  if business:joined.append(dict(sequence=i,request_id=rid,backend=ss[0]['backend_id'],TTFT_ms=row['TTFT_ms'],TPOT_ms=row['TPOT_ms'],sent_payload_sha256=c.hashlib.sha256(c.canon(payload)).hexdigest()))
 assert len(stages)==len(rows)+4 and len(rows)>32
 trace=[json.loads(l) for l in (root/'iterations.jsonl').read_text('utf-8').splitlines()]
 assert trace[0]['type']=='header' and trace[-1]['type']=='footer' and all(v==0 for v in trace[-1]['dropped'].values())
 assert sum(trace[-1]['records'].values())==len(trace)-2
 if side=='G':
  for name in ['cache-before.json','cache-after.json']:assert read(root/name).get('enabled') is False
  instances=read(root/'debug-instances.json')
  if c.ROUTING_MODE=='round_robin':assert instances.get('enabled') is False
  else:assert instances.get('enabled') is not False
  logs=[]
  for line in (root/'logs/gateway.log').read_text('utf-8',errors='replace').splitlines():
   if line.startswith('{'):
    try:logs.append(json.loads(line))
    except ValueError:pass
  assert not any(v.get('event',v.get('msg')) in ('cache_enabled','prefix_affinity_enabled') for v in logs)
  if c.ROUTING_MODE=='round_robin':
   assert any(v.get('event',v.get('msg'))=='routing_strategy' and v.get('strategy')=='round_robin' for v in logs)
   assert not any(v.get('decode_guard_decision') is not None for v in logs)
  (root/'routing-audit.json').write_text(json.dumps(dict(mode=c.ROUTING_MODE,instance_registry_enabled=instances.get('enabled'),observed_route_reasons=dict(collections.Counter(str(v['route_reason']) for v in logs if 'route_reason' in v)),postselect_decode_guard_records=sum(v.get('decode_guard_decision') is not None for v in logs)),ensure_ascii=False,indent=2),encoding='utf-8')
  closures=read(root/'closures.json');assert [v['name'] for v in closures]==['gateway'] and not closures[0]['forced']
 else:assert not (root/'cache-before.json').exists()
 assert {v['name'] for v in read(root/'processes.json')}==({'shared-gpu','gateway'} if side=='G' else {'shared-gpu'})
 assert read(root/'cleanup.json')['all_ports_free']
 shared=read(root/'shared-closure.json');assert not shared['forced'] and shared['exit_code']==0 and shared['job_after']['active_processes']==0
 cap=capacity.analyze(root);assert cap['client_peak_inflight']==32 and cap['backend_status_errors']==0
 span=(max(x['end_perf_ns'] for x in rows)-min(x['start_perf_ns'] for x in rows))/1e9
 out=dict(status='PASS_CACHE_BYPASSED_SINGLE_ORIGIN_PER_REQUEST',n=len(rows),TTFT_ms=c.metrics(v['TTFT_ms'] for v in rows),TPOT_ms=c.metrics(v['TPOT_ms'] for v in rows),RPS=len(rows)/span,receive_seconds=span,errors=0,replays=0,actual_peak=32,origin_replicas=dict(collections.Counter(v['backend'] for v in joined)),raw_sha256=c.sha(root/'raw/requests.jsonl'),trace_sha256=c.sha(root/'iterations.jsonl'),trace_footer=trace[-1],capacity=cap)
 (root/'joined.json').write_text(json.dumps(joined,ensure_ascii=False),encoding='utf-8')
 (root/'audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8');return out
def run():
 leasepath=TEAM/'integration/scheduler-only-c32-window.json';lease=read(leasepath)
 assert lease['state']=='GRANTED' and lease.get('owner_thread',lease.get('executor_chat'))=='01a1d907-b2b5-7e43-8cdc-d985b0695553'
 req=read(R/'request.json');prep=read(R/'prepared.json');cfg=read(R/'config.json')
 for n,digest in prep['binaries'].items():assert c.sha(R/'bin'/n)==digest
 assert c.sha(R/'config.json')==prep['config_sha256'] and c.sha(H/'profile/qwen38-27b-2xa100-int4.json')==prep['profile_sha256']
 old=read(TEAM/'member-validation/int4-c256-user01-E02/intake.json')
 for p in [c.AS/'inputs/inputs.jsonl',c.AS/'inputs/labels.jsonl']:assert c.sha(p)==old['pins'][str(p)]
 assert prep['profile_sha256']==old['runtime_profile_sha256']
 assert not cfg['cache']['enabled'] and not cfg['cache']['l3']['enabled'] and not cfg['prefix']['enabled'] and not cfg['routing']['affinity_override']['enabled'] and not cfg['metrics']['latency_phases']['enabled']
 for port in c.PORTS:
  with socket.socket() as s:s.bind(('127.0.0.1',port))
 assert shutil.disk_usage(R).free>2*2**30
 (R/'runs').mkdir(exist_ok=False);(R/'runtime').mkdir(exist_ok=False)
 inputs=[json.loads(l) for l in (c.AS/'inputs/inputs.jsonl').read_text('utf-8').splitlines()];labels=[json.loads(l) for l in (c.AS/'inputs/labels.jsonl').read_text('utf-8').splitlines()];assert len(inputs)==len(labels)==65536
 started=time.monotonic();c.END=started+1000;c.setup=setup;c.close=close
 result=dict(status='RUNNING',request=req,arms=[],real_GPU='NOT_RUN',formal_score=False)
 lease.update(state='RUNNING_SCHEDULER_ONLY_C32',diagnosis_root=str(R));leasepath.write_text(json.dumps(lease,ensure_ascii=False,indent=2),encoding='utf-8')
 try:
  preflight()
  for name in req['order']:
   side='D' if name.startswith('D') else 'G';arm=R/'runs'/name;arm.mkdir();shutil.copytree(H/'profile',arm/'profile');shutil.copy2(H/'sample_resources.py',arm/'sample_resources.py')
   c.R=arm;c.RUNTIME_ROOT=R/'runtime'/name;c.SIM_BINARY=R/'bin/shared-gpu-trace.exe';c.GATEWAY_BINARY=R/'bin/gateway-observe.exe';c.ROUTING_MODE='round_robin' if name.startswith('R') else 'dynamic'
   c.SIM_EXTRA_ARGS=['-iteration-trace',str(arm/side/'iterations.jsonl'),'-iteration-trace-cap','50000']
   print(name+' START C32 CACHE_OFF '+c.ROUTING_MODE,flush=True)
   summary=c.arm(side,cfg,inputs,labels);checked=audit(arm/side,side,inputs,labels)
   result['arms'].append(dict(name=name,mode='direct' if side=='D' else c.ROUTING_MODE,summary=summary,audit=checked));save('progress.json',result)
   print(name+' CLOSED '+json.dumps({k:checked[k] for k in ['n','TTFT_ms','RPS','origin_replicas']}),flush=True)
  result['status']='PASS_SCHEDULER_ONLY_C32_DIAGNOSIS'
 except BaseException:
  result.update(status='FAILED_RETAINED',error=traceback.format_exc());print(result['error'],flush=True)
 finally:
  free=[]
  for port in c.PORTS:
   try:
    with socket.socket() as s:s.bind(('127.0.0.1',port));free.append(port)
   except OSError:pass
  result.update(elapsed_seconds=time.monotonic()-started,all_ports_free=free==c.PORTS,ports_free=free,monitors_joined=not monitors);save('result.json',result)
  lease=read(leasepath);lease.update(state='RETURNED',diagnostic_result=str(R/'result.json'),all_ports_free=free==c.PORTS,elapsed_seconds=result['elapsed_seconds']);leasepath.write_text(json.dumps(lease,ensure_ascii=False,indent=2),encoding='utf-8')
 return int(result['status']!='PASS_SCHEDULER_ONLY_C32_DIAGNOSIS' or not result['all_ports_free'])
if __name__=='__main__':raise SystemExit(run())
