"""Switch D52 MPS only while holding the benchmark lock; restore on failure."""
import argparse,json,pathlib,shutil,socket,sys,time,urllib.request
R=pathlib.Path(__file__).resolve().parent

def drained():
 for port in [19011,19012,19013,19014]:
  with urllib.request.urlopen(f'http://127.0.0.1:{port}/metrics',timeout=10) as response:raw=response.read().decode()
  values=[float(line.split()[-1]) for line in raw.splitlines() if line.startswith(('vllm:num_requests_running{','vllm:num_requests_waiting{'))]
  assert len(values)>=2 and sum(values)==0,'Inference is not drained'

def main():
 p=argparse.ArgumentParser();p.add_argument('mode',choices=['enable','disable']);p.add_argument('--execute',action='store_true');a=p.parse_args()
 if not a.execute:print(json.dumps({'mode':a.mode,'node_limits_unchanged':True,'MPS_thread_percent':100,'compute_mode_unchanged':True}));return
 assert sys.platform=='linux','Execution is Linux-only; dry-run is available locally'
 import fcntl
 import manage_d52 as mgr
 cfg=mgr.read('runtime.json');assert socket.gethostname()==cfg['hostname']
 with pathlib.Path(cfg['lock']).open('a+') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);drained()
  before=R/'runtime-before-mps.json'
  if a.mode=='enable':
   assert not before.exists(),'MPS trial has already been prepared'
   shutil.copy2(R/'runtime.json',before);before.chmod(0o600)
   assert all(mgr.status()['health'].values())
   mgr.stop_rows(mgr.read('processes.json'))
   cfg['mps']={'enabled':True,'pipe':str(R/'mps/pipe'),'logs':str(R/'mps/logs')}
   for s in cfg['services']:
    if s['name'].startswith('vllm-') or s['name'] in ['embedding','reranker']:
     s['env'].update(CUDA_MPS_PIPE_DIRECTORY=cfg['mps']['pipe'],CUDA_MPS_LOG_DIRECTORY=cfg['mps']['logs'])
   mgr.save('runtime.json',cfg)
   try:mgr.start()
   except BaseException:
    mgr.stop_rows(mgr.read('processes.json'));mgr.save('runtime.json',json.loads(before.read_text()));mgr.start()
    mgr.save('mps-trial-status.json',{'stage':'ROLLED_BACK','unix':time.time()});raise
   mgr.save('mps-trial-status.json',{'stage':'ENABLED','unix':time.time(),'node_limits_unchanged':True})
  else:
   assert before.exists() and cfg.get('mps',{}).get('enabled')
   mgr.stop_rows(mgr.read('processes.json'));mgr.save('runtime.json',json.loads(before.read_text()));mgr.start()
   mgr.save('mps-trial-status.json',{'stage':'DISABLED_RESTORED','unix':time.time()})
if __name__=='__main__':main()
