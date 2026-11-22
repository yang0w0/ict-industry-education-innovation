import copy,fcntl,hashlib,json,os,pathlib,shutil,subprocess,time,urllib.request
import psutil,yaml
R=pathlib.Path(__file__).resolve().parent
D=pathlib.Path(os.environ['ROUTECACHE_DEPLOY_ROOT'])
assert D.is_absolute()
binary=D/'gateway-latest'; config=D/'config/gateway-l3.yaml'
lock=(D.parent/'routecache-real4-performance.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
from evaluate4030 import main as evaluate
assert evaluate(R)['target_met_three_repeats'], '40/30 three-repeat gate not passed'
shutil.copy2(R/'gateway-candidate',R/'gateway')
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def save(name,data):
 p=R/name;p.write_text(json.dumps(data,ensure_ascii=False,indent=2));p.chmod(0o600)
def request(port,path,body=None):
 q=urllib.request.Request(f'http://127.0.0.1:{port}'+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
 with urllib.request.urlopen(q,timeout=30) as r:return json.loads(r.read())
def ready(p,port):
 for _ in range(100):
  if p.poll() is not None:raise RuntimeError('Gateway exited; see isolated startup log')
  try:request(port,'/healthz');return
  except OSError:time.sleep(.2)
 raise TimeoutError('Gateway readiness timeout')
def start(path,conf,env,log,cwd):
 with log.open('ab') as f:return subprocess.Popen([str(path),'-config',str(conf)],cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
old=[p for p in psutil.process_iter(['cmdline']) if p.info['cmdline']==[str(binary),'-config',str(config)]]
assert len(old)==1
old=old[0];old_id=(old.pid,old.create_time());env=old.environ();cwd=old.cwd()
preflight=json.loads((R/'preflight.json').read_text())
assert sha(binary)==preflight['production_binary_sha256'] and sha(config)==preflight['production_config_sha256'], 'Production changed after benchmark'
from campaign import engines as engine_identities
assert engine_identities()==json.loads((R/'engines.json').read_text()), 'Engines changed after benchmark'
assert sha(R/'gateway')==json.loads((R/'build-receipt.json').read_text())['binary_sha256']
(R/'gateway').chmod(0o700)
cfg=yaml.safe_load(config.read_text());limits={}
engines={}
for p in psutil.process_iter(['cmdline']):
 a=p.info['cmdline'] or []
 if '--port' in a and any('/bin/vllm' in s for s in a):
  port=int(a[a.index('--port')+1])
  if port in [19011,19012,19013,19014]:engines[port]=(int(a[a.index('--max-num-seqs')+1]),int(a[a.index('--max-model-len')+1]))
assert len(engines)==4
for ep in cfg['models'][0]['endpoints']:
 port=int(ep['url'].rsplit(':',1)[1]);n,context=engines[port];assert n>0 and context==32768
 limits[ep['id']]={'max_inflight_requests':n}
 raw=urllib.request.urlopen(f'http://127.0.0.1:{port}/metrics',timeout=10).read().decode()
 values=[float(x.split()[-1]) for x in raw.splitlines() if x.startswith(('vllm:num_requests_running{','vllm:num_requests_waiting{'))]
 assert len(values)>=2 and all(x==0 for x in values)
cfg['routing'].pop('first_token_gpu_groups',None)
cfg['routing'].pop('first_token_replica_penalty_ms',None)
cfg['routing']['first_token_joint']={'mode':'enforce'}
cfg['routing']['max_concurrency_per_instance']=0
cfg['routing']['admission']={'enabled':True,'fallback':'off','overrides':limits}
candidate=R/'production-candidate.yaml';candidate.write_text(yaml.safe_dump(cfg,sort_keys=False,allow_unicode=True));candidate.chmod(0o600)
subprocess.run([str(R/'gateway'),'-config',str(candidate),'-check-config'],env=env,check=True,timeout=30)
backup=R/'backup'
if backup.exists():
 assert sha(binary)==sha(backup/'gateway') and sha(config)==sha(backup/'gateway.yaml')
else:
 backup.mkdir();backup.chmod(0o700)
 shutil.copy2(binary,backup/'gateway');shutil.copy2(config,backup/'gateway.yaml')
save('private-process-environment.json',env)
receipt={'old_pid':old_id[0],'old_create_time':old_id[1],'old_binary_sha256':sha(binary),'new_binary_sha256':sha(R/'gateway'),'old_config_sha256':sha(config),'new_config_sha256':sha(candidate),'node_limits':limits,'node_limit_source':'live vLLM --max-num-seqs','rollback_binary':str(backup/'gateway'),'rollback_config':str(backup/'gateway.yaml'),'stage':'PREPARED'}
receipt.update(deployment_root=str(D),original_cwd=cwd)
save('deployment-receipt.json',receipt)
smoke=copy.deepcopy(cfg);smoke['server']['listen']='127.0.0.1:28094';smoke['cache']['enabled']=False;smoke['cache']['l3']['enabled']=False
sp=R/'smoke.yaml';sp.write_text(yaml.safe_dump(smoke,sort_keys=False));sp.chmod(0o600)
p=start(R/'gateway',sp,env,R/'smoke.log',cwd)
try:
 ready(p,28094)
 response=request(28094,'/v1/chat/completions',{'model':cfg['models'][0]['name'],'messages':[{'role':'user','content':'Compute 17 + 25. Reply only with the integer.'}],'temperature':0,'max_tokens':32,'stream':False})
 assert response['choices'][0]['message']['content'].strip()=='42'
 assert response['choices'][0]['finish_reason']=='stop'
 receipt['smoke_passed']=True
finally:
 p.terminate();p.wait(timeout=30)
assert (old.pid,old.create_time())==old_id
old.terminate();old.wait(timeout=45)
try:
 shutil.copy2(R/'gateway',D/'gateway-latest.next');os.replace(D/'gateway-latest.next',binary)
 shutil.copy2(candidate,D/'config/gateway-l3.yaml.next');os.replace(D/'config/gateway-l3.yaml.next',config)
 p=start(binary,config,env,R/'production-gateway.log',cwd);ready(p,18080)
 receipt.update(stage='DEPLOYED',new_pid=p.pid,new_create_time=psutil.Process(p.pid).create_time(),deployed_unix=time.time(),health=request(18080,'/healthz'))
except BaseException:
 if 'p' in locals() and p.poll() is None:p.terminate();p.wait(timeout=30)
 shutil.copy2(backup/'gateway',D/'gateway-latest.rollback');os.replace(D/'gateway-latest.rollback',binary)
 shutil.copy2(backup/'gateway.yaml',config)
 rollback=start(binary,config,env,R/'rollback.log',cwd);ready(rollback,18080)
 receipt.update(stage='ROLLED_BACK',rollback_pid=rollback.pid);save('deployment-receipt.json',receipt);raise
save('deployment-receipt.json',receipt)
print(json.dumps(receipt))
