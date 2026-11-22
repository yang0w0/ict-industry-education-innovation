import fcntl,json,pathlib,subprocess,sys,time,urllib.request
import psutil
R=pathlib.Path(__file__).resolve().parent
TARGET=int(sys.argv[1]);assert TARGET in (4096,8192)
PORTS={19011,19012,19013,19014}
lock=(R.parent/'routecache-real4-performance.lock').open('a+')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
def save(name,data):
 p=R/name;tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(data,indent=2));tmp.chmod(0o600);tmp.replace(p)
def state(stage,**kw):
 data=dict(stage=stage,target=TARGET,unix=time.time());data.update(kw);save('batch-status.json',data)
def engines():
 out={}
 for p in psutil.process_iter(['cmdline']):
  a=p.info['cmdline'] or []
  if '--port' in a and any('/bin/vllm' in x for x in a):
   port=int(a[a.index('--port')+1])
   if port in PORTS:
    assert port not in out
    assert a[a.index('--max-num-seqs')+1]=='32' and a[a.index('--max-model-len')+1]=='32768'
    out[port]=p
 assert set(out)==PORTS
 return out
def alive(p):
 try:return p.is_running() and p.status()!=psutil.STATUS_ZOMBIE
 except psutil.NoSuchProcess:return False
def stop(procs):
 descendants=[]
 for p in procs:
  if alive(p):descendants+=p.children(recursive=True);p.terminate()
 psutil.wait_procs(procs,timeout=45)
 remaining=[p for p in procs+descendants if alive(p)]
 for p in remaining:p.terminate()
 _,remaining=psutil.wait_procs(remaining,timeout=20)
 for p in remaining:
  if alive(p):p.kill()
 psutil.wait_procs(remaining,timeout=10)
 assert not any(alive(p) for p in procs+descendants)
def healthy(port):
 try:
  with urllib.request.urlopen(f'http://127.0.0.1:{port}/health',timeout=2) as r:return r.status==200
 except OSError:return False
def start_all(snap,batch,launched):
 for ports in ([19011,19013],[19012,19014]):
  state('STARTING',batch=batch,ports=ports)
  pending={}
  for port in ports:
   row=snap[str(port)];a=list(row['args']);a[a.index('--max-num-batched-tokens')+1]=str(batch)
   with (R/f'engine-{port}-batch{batch}.log').open('ab') as log:
    p=subprocess.Popen(a,cwd=row['cwd'],env=row['env'],stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
   launched.append(psutil.Process(p.pid));pending[port]=p
  deadline=time.monotonic()+900
  while pending and time.monotonic()<deadline:
   for port,p in list(pending.items()):
    if p.poll() is not None:raise RuntimeError(f'Engine {port} exited {p.returncode}')
    if healthy(port):del pending[port]
   if pending:time.sleep(3)
  if pending:raise TimeoutError(f'Engine health deadline: {list(pending)}')
current=engines()
for port in sorted(PORTS):
 raw=urllib.request.urlopen(f'http://127.0.0.1:{port}/metrics',timeout=10).read().decode()
 assert all(float(x.split()[-1])==0 for x in raw.splitlines() if x.startswith(('vllm:num_requests_running{','vllm:num_requests_waiting{')))
snapshot={str(port):dict(pid=p.pid,created=p.create_time(),args=p.cmdline(),cwd=p.cwd(),env=p.environ()) for port,p in current.items()}
if not (R/'private-engine-original.json').exists():save('private-engine-original.json',snapshot)
save('private-engine-before.json',snapshot)
prior_batches={r['args'][r['args'].index('--max-num-batched-tokens')+1] for r in snapshot.values()};assert len(prior_batches)==1
prior=int(next(iter(prior_batches)));assert prior!=TARGET
state('STOPPING',previous_batch=prior)
launched=[]
try:
 stop(list(current.values()))
 start_all(snapshot,TARGET,launched)
 live=engines()
 assert all(healthy(p) for p in PORTS)
 receipt={'target_batch':TARGET,'previous_batch':prior,'node_max_num_seqs':32,'max_model_len':32768,'engines':{str(port):{'pid':p.pid,'args':p.cmdline()} for port,p in live.items()},'health_all_200':True,'unix':time.time()}
 save(f'batch{TARGET}-receipt.json',receipt);state('READY',**receipt)
except BaseException as e:
 state('ROLLING_BACK',error=repr(e),previous_batch=prior)
 stop(launched+[p for p in current.values() if alive(p)])
 recovery=[]
 try:
  start_all(snapshot,prior,recovery);state('ROLLED_BACK',error=repr(e),restored_batch=prior)
 except BaseException as e2:state('ROLLBACK_FAILED',error=repr(e),rollback_error=repr(e2));raise
 raise
