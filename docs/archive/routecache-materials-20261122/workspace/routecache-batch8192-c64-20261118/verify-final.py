import fcntl,hashlib,json,pathlib,sys,time,urllib.request
import psutil,yaml
R=pathlib.Path(__file__).resolve().parent
D=R.parent/'routecache-two-per-gpu-20261117'
TARGET=int(sys.argv[1]);assert TARGET in (4096,8192)
lock=(R.parent/'routecache-real4-performance.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
cfg=yaml.safe_load((D/'config/gateway-l3.yaml').read_text())
binary=hashlib.sha256((D/'gateway-latest').read_bytes()).hexdigest()
assert binary=='a501fe9bf99a95c53e302113ef33cb638b722c328994bf988c048e278a3f1f83'
g=[p for p in psutil.process_iter(['cmdline']) if p.info['cmdline']==[str(D/'gateway-latest'),'-config',str(D/'config/gateway-l3.yaml')]]
assert len(g)==1
assert hashlib.sha256((pathlib.Path('/proc')/str(g[0].pid)/'exe').read_bytes()).hexdigest()==binary
assert cfg['routing']['max_concurrency_per_instance']==0 and not cfg['routing'].get('first_token_gpu_groups')
limits=cfg['routing']['admission']['overrides'];assert len(limits)==4 and all(x['max_inflight_requests']==32 for x in limits.values())
engines={}
for p in psutil.process_iter(['cmdline']):
 a=p.info['cmdline'] or []
 if '--port' in a and any('/bin/vllm' in x for x in a):
  port=int(a[a.index('--port')+1])
  if port in [19011,19012,19013,19014]:
   assert a[a.index('--max-num-batched-tokens')+1]==str(TARGET)
   assert a[a.index('--max-num-seqs')+1]=='32' and a[a.index('--max-model-len')+1]=='32768'
   raw=urllib.request.urlopen(f'http://127.0.0.1:{port}/metrics',timeout=10).read().decode()
   assert all(float(x.split()[-1])==0 for x in raw.splitlines() if x.startswith(('vllm:num_requests_running{','vllm:num_requests_waiting{')))
   engines[str(port)]={'pid':p.pid,'max_num_seqs':32,'max_model_len':32768,'max_num_batched_tokens':TARGET,'gpu_index':p.environ()['CUDA_VISIBLE_DEVICES']}
assert len(engines)==4
health={}
for port in [18080,19011,19012,19013,19014,18191,18192,6333]:
 path='/healthz' if port in [18080,6333] else '/health'
 with urllib.request.urlopen(f'http://127.0.0.1:{port}'+path,timeout=10) as r:health[str(port)]=r.status
assert all(v==200 for v in health.values())
body={'model':cfg['models'][0]['name'],'messages':[{'role':'user','content':'Compute 17 + 25. Reply only with the integer.'}],'temperature':0,'max_tokens':32,'stream':False}
request=urllib.request.Request('http://127.0.0.1:18080/v1/chat/completions',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
with urllib.request.urlopen(request,timeout=60) as r:response=json.loads(r.read())
assert response['choices'][0]['message']['content'].strip()=='42' and response['choices'][0]['finish_reason']=='stop'
result={'stage':'KEPT_BATCH8192' if TARGET==8192 else 'RESTORED_V1_BATCH4096','gateway_binary_sha256':binary,'gateway_pid':g[0].pid,'batch_tokens':TARGET,'node_limits':limits,'engines':engines,'health':health,'production_smoke_17_plus_25':True,'experimental_gpu_routing_removed':True,'formal_acceptance':False,'unix':time.time()}
(R/'final-state.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
