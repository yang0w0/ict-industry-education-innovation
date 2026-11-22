"""MPS lifecycle for one private pipe directory; no GPU resource partitioning."""
import json,os,pathlib,subprocess,time
import psutil

def env(cfg):
 c=cfg['mps'];e=dict(os.environ)
 for k in list(e):
  if k.startswith('CUDA_MPS_'):e.pop(k)
 e.update(CUDA_MPS_PIPE_DIRECTORY=c['pipe'],CUDA_MPS_LOG_DIRECTORY=c['logs'],CUDA_VISIBLE_DEVICES=','.join(cfg['gpu_uuids']))
 return e

def control(cfg,command):
 p=subprocess.run(['/usr/bin/nvidia-cuda-mps-control'],input=command+'\n',text=True,capture_output=True,env=env(cfg),timeout=30)
 if p.returncode:raise RuntimeError('MPS '+command+': '+p.stderr.strip())
 return p.stdout.strip()

def pids(text):
 if not text.strip():return []
 assert all(x.isdigit() for x in text.split()),'Unexpected MPS process list: '+text
 return [int(x) for x in text.split()]

def clients(cfg):
 return [(server,client) for server in pids(control(cfg,'get_server_list')) for client in pids(control(cfg,f'get_client_list {server}'))]

def controller(cfg):
 path=pathlib.Path(cfg['mps']['pipe'])/'nvidia-cuda-mps-control.pid'
 if not path.exists():return None
 try:
  p=psutil.Process(int(path.read_text().strip()))
  assert pathlib.Path(p.cmdline()[0]).name=='nvidia-cuda-mps-control'
  assert p.environ().get('CUDA_MPS_PIPE_DIRECTORY')==cfg['mps']['pipe']
  return p if p.status()!=psutil.STATUS_ZOMBIE else None
 except psutil.NoSuchProcess:return None

def start(cfg):
 if not cfg.get('mps',{}).get('enabled'):return
 assert not controller(cfg),'An MPS controller already owns this pipe'
 for key in ['pipe','logs']:pathlib.Path(cfg['mps'][key]).mkdir(mode=0o700,parents=True,exist_ok=True)
 subprocess.run(['/usr/bin/nvidia-cuda-mps-control','-d'],env=env(cfg),check=True,timeout=30,capture_output=True,text=True)
 for _ in range(30):
  if controller(cfg):break
  time.sleep(.2)
 assert controller(cfg),'MPS controller did not start'
 assert control(cfg,'get_default_active_thread_percentage')=='100','MPS must retain full native resources'
 control(cfg,'start_server -uid '+str(os.getuid()))
 for _ in range(50):
  servers=pids(control(cfg,'get_server_list'))
  if servers and all(control(cfg,f'get_server_status {p}')=='ACTIVE' for p in servers):return
  time.sleep(.2)
 raise RuntimeError('MPS server is not active')

def owned_pids(rows):
 result=set()
 for row in rows:
  try:
   p=psutil.Process(row['pid'])
   if p.create_time()!=row['created'] or p.status()==psutil.STATUS_ZOMBIE:continue
   result.add(p.pid);result.update(q.pid for q in p.children(recursive=True))
  except psutil.NoSuchProcess:pass
 return result

def terminate_owned(cfg,rows):
 if not cfg.get('mps',{}).get('enabled') or not controller(cfg):return
 active=clients(cfg);owned=owned_pids(rows)
 assert all(client in owned for _,client in active),'MPS contains an unowned client; no termination issued'
 for server,client in active:
  assert control(cfg,f'terminate_client {server} {client}')=='0','MPS client termination failed'

def stop(cfg):
 if not cfg.get('mps',{}).get('enabled') or not controller(cfg):return
 assert not clients(cfg),'MPS clients remain'
 p=controller(cfg);control(cfg,'quit')
 try:p.wait(timeout=20)
 except psutil.TimeoutExpired:raise RuntimeError('MPS controller did not stop')

def verify(cfg,rows):
 assert controller(cfg),'MPS controller absent'
 active=clients(cfg);ids={client for _,client in active};owned=owned_pids(rows)
 assert ids and ids<=owned,'Unexpected MPS clients'
 services=[]
 for row in rows:
  if row['name'].startswith('vllm-') or row['name'] in ['embedding','reranker']:
   assert ids&owned_pids([row]),'Service bypassed MPS: '+row['name']
   services.append(row['name'])
 assert len(services)==6,'Expected four inference and two L3 GPU services'
 return {'services_verified':services,'clients':active,'active_thread_percentage':control(cfg,'get_default_active_thread_percentage')}
