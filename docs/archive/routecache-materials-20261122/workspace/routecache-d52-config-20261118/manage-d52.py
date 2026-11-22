"""D52 service lifecycle; operates only on recorded processes from this directory."""
import argparse,fcntl,json,os,pathlib,signal,socket,subprocess,time,urllib.request
import psutil

R=pathlib.Path(__file__).resolve().parent
def save(name,data):
 p=R/name;t=p.with_suffix('.tmp');t.write_text(json.dumps(data,indent=2));t.chmod(0o600);t.replace(p)
def read(name):return json.loads((R/name).read_text())
def owned(row):
 try:
  p=psutil.Process(row['pid'])
  return p if p.create_time()==row['created'] and p.status()!=psutil.STATUS_ZOMBIE else None
 except psutil.NoSuchProcess:return None
def healthy(s):
 try:
  with urllib.request.urlopen('http://127.0.0.1:'+str(s['port'])+s['health'],timeout=2) as response:return response.status==200
 except OSError:return False
def status():
 cfg=read('runtime.json');rows=read('processes.json') if (R/'processes.json').exists() else []
 return {'hostname':socket.gethostname(),'processes':[dict(name=r['name'],pid=r['pid'],alive=bool(owned(r))) for r in rows],'health':{s['name']:healthy(s) for s in cfg['services']}}
def stop_rows(rows):
 import mps_control
 cfg=read('runtime.json');mps_control.terminate_owned(cfg,rows)
 live=[]
 for row in reversed(rows):
  p=owned(row)
  if not p:continue
  assert os.getpgid(p.pid)==p.pid
  os.killpg(p.pid,signal.SIGTERM);live.append(p)
 _,alive=psutil.wait_procs(live,timeout=45)
 for p in alive:
  row=next(r for r in rows if r['pid']==p.pid)
  if owned(row):os.killpg(p.pid,signal.SIGKILL)
 _,alive=psutil.wait_procs(alive,timeout=10)
 assert not alive,'Owned processes remain'
 mps_control.stop(cfg)
def start():
 cfg=read('runtime.json');assert socket.gethostname()==cfg['hostname']
 actual=subprocess.check_output(['nvidia-smi','--query-gpu=uuid','--format=csv,noheader'],text=True).split()
 assert actual==cfg['gpu_uuids'],'GPU index/UUID mapping changed; regenerate config'
 occupied={c.laddr.port for c in psutil.net_connections('inet') if c.status=='LISTEN'}
 assert not (occupied&{s['port'] for s in cfg['services']}),'Target ports already in use; inspect status'
 prior=read('processes.json') if (R/'processes.json').exists() else []
 assert not any(owned(r) for r in prior),'Previous owned service is still alive'
 rows=[]
 try:
  import mps_control
  mps_control.start(cfg)
  for wave in sorted({s['wave'] for s in cfg['services']}):
   pending=[]
   for s in [s for s in cfg['services'] if s['wave']==wave]:
    env=dict(os.environ,**s['env'])
    with (R/(s['name']+'.log')).open('ab') as log:
     p=subprocess.Popen(s['args'],cwd=s['cwd'],env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    rows.append({'name':s['name'],'pid':p.pid,'created':psutil.Process(p.pid).create_time()});save('processes.json',rows)
    pending.append((s,p))
   save('startup-status.json',{'stage':'STARTING','wave':wave,'pending':[s['name'] for s,p in pending]})
   end=time.monotonic()+1200
   while pending:
    for s,p in list(pending):
     if p.poll() is not None:raise RuntimeError(s['name']+' exited; inspect its startup log')
     if healthy(s):pending.remove((s,p))
    if pending and time.monotonic()>end:raise TimeoutError('Health timeout: '+str([s['name'] for s,p in pending]))
    if pending:time.sleep(2)
  result=dict(stage='READY',**status())
  if cfg.get('mps',{}).get('enabled'):result['mps']=mps_control.verify(cfg,rows)
  save('startup-status.json',result);print(json.dumps(result),flush=True)
 except BaseException as error:
  save('startup-status.json',{'stage':'FAILED','error':str(error)});stop_rows(rows);raise
def main():
 p=argparse.ArgumentParser();p.add_argument('action',choices=['start','stop','status']);args=p.parse_args()
 if args.action=='status':print(json.dumps(status()));return
 with pathlib.Path(read('runtime.json')['lock']).open('a+') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  if args.action=='start':start()
  else:stop_rows(read('processes.json') if (R/'processes.json').exists() else []);save('startup-status.json',{'stage':'STOPPED'})
if __name__=='__main__':main()
