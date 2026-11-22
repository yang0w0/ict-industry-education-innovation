import concurrent.futures, csv, io, json, os, pathlib, subprocess, threading, time, urllib.request
import psutil

PORTS=[19011,19012,19013,19014]
class Monitor:
 def __init__(self,folder,gateway=False):
  self.folder=pathlib.Path(folder);self.gateway=gateway;self.stop_event=threading.Event();self.thread=None
  (self.folder/'prometheus').mkdir(exist_ok=True);(self.folder/'diagnostics').mkdir(exist_ok=True)
  self.sources={str(p):f'http://127.0.0.1:{p}/metrics' for p in PORTS}
  self.sources['qdrant']='http://127.0.0.1:6333/metrics'
  self.sources['embedding']='http://127.0.0.1:18191/metrics'
  self.sources['reranker']='http://127.0.0.1:18192/metrics'
  if gateway:self.sources['gateway']='http://127.0.0.1:28093/metrics'
  self.debug=['cache','instances?explain=Qwen3.6-27B-INT4','latency-phases','accept-timing','miss-tail','pressure','affinity','ratelimit']
 def request(self,name,url,stamp,diagnostic=False):
  started=time.time()
  try:
   with urllib.request.urlopen(url,timeout=2) as r:status=r.status;body=r.read()
   dest=self.folder/('diagnostics' if diagnostic else 'prometheus')/(str(stamp)+'-'+name+('.json' if diagnostic else '.prom'))
   dest.write_bytes(body)
   return {'name':name,'status':status,'bytes':len(body),'elapsed':time.time()-started}
  except Exception as e:return {'name':name,'error':repr(e),'elapsed':time.time()-started}
 def snapshot(self,stamp):
  with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
   out=list(pool.map(lambda pair:self.request(*pair,stamp),self.sources.items()))
  if self.gateway:
   for name in self.debug:out.append(self.request(name.split('?')[0],'http://127.0.0.1:28093/debug/'+name,stamp,True))
  (self.folder/'diagnostics'/f'{stamp}-collection-status.json').write_text(json.dumps(out))
 def start(self):
  self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
 def stop(self):
  self.stop_event.set();self.thread.join(timeout=30)
  if self.thread.is_alive():raise RuntimeError('Monitor did not finish')
 def run(self):
  prior_cpu=None;prior_time=None;tick=0
  with (self.folder/'resources.jsonl').open('w') as output, concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
   while not self.stop_event.is_set():
    begin=time.monotonic();now=time.time();stamp=int(now*1000);row={'unix':now,'monotonic':begin,'tick':tick,'sampling_errors':[]}
    for prefix,root,names in [('cgroup','/sys/fs/cgroup',['cpu.stat','cpu.max','memory.current','memory.peak','memory.stat','memory.events','io.stat','pids.current','pids.events','cpu.pressure','memory.pressure','io.pressure']),('proc','/proc',['stat','loadavg','meminfo','vmstat','net/dev','net/sockstat','net/netstat','net/snmp','pressure/cpu','pressure/memory','pressure/io'])]:
     row[prefix]={}
     for name in names:
      try:row[prefix][name]=(pathlib.Path(root)/name).read_text()
      except OSError as e:row['sampling_errors'].append(prefix+'/'+name+':'+str(e))
    try:
     cpu=dict(line.split() for line in row['cgroup']['cpu.stat'].splitlines());used=int(cpu['usage_usec'])
     row['cpu_cores']=(used-prior_cpu)/1e6/(now-prior_time) if prior_cpu is not None else None
     prior_cpu=used;prior_time=now;row['memory_bytes']=int(row['cgroup']['memory.current'])
    except (KeyError,ValueError):pass
    try:
     fields=['index','uuid','utilization.gpu','utilization.memory','memory.used','memory.free','temperature.gpu','power.draw','clocks.sm','clocks.mem']
     p=subprocess.run(['nvidia-smi','--query-gpu='+','.join(fields),'--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=3)
     row['gpus']=[dict(zip(fields,[x.strip() for x in v])) for v in csv.reader(io.StringIO(p.stdout))]
     p=subprocess.run(['nvidia-smi','--query-compute-apps=pid,process_name,gpu_uuid,used_memory','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=3)
     row['gpu_processes_csv']=p.stdout
     if tick%10==0:
      p=subprocess.run(['nvidia-smi','-q','-x'],capture_output=True,text=True,timeout=3)
      (self.folder/'diagnostics'/f'{stamp}-nvidia-full.xml').write_text(p.stdout)
    except Exception as e:row['sampling_errors'].append('gpu:'+repr(e))
    row['processes']=[]
    for p in psutil.process_iter(['pid','name','cmdline','create_time','cpu_times','memory_info','num_threads']):
     try:
      a=p.info;cmd=' '.join(a['cmdline'] or [])
      if not any(s in cmd.lower() for s in ['vllm','llama-server','gateway','qdrant','aiperf','campaign.py']):continue
      item={k:a[k] for k in ['pid','name','create_time','num_threads']}
      item['cpu_times']=a['cpu_times']._asdict();item['memory_info']=a['memory_info']._asdict();item['fds']=p.num_fds()
      item['io']=p.io_counters()._asdict();item['context_switches']=p.num_ctx_switches()._asdict();row['processes'].append(item)
     except (psutil.Error,OSError):continue
    row['scrapes']=list(pool.map(lambda pair:self.request(*pair,stamp),self.sources.items()))
    if self.gateway and tick%2==0:
     row['debug_scrapes']=list(pool.map(lambda name:self.request(name.split('?')[0],'http://127.0.0.1:28093/debug/'+name,stamp,True),self.debug))
    try:
     states={}
     for f in ['/proc/net/tcp','/proc/net/tcp6']:
      for line in pathlib.Path(f).read_text().splitlines()[1:]:
       state=line.split()[3];states[state]=states.get(state,0)+1
     row['tcp_state_counts']=states
    except OSError:pass
    row['collection_seconds']=time.monotonic()-begin
    output.write(json.dumps(row,ensure_ascii=False)+'\n');output.flush();tick+=1
    self.stop_event.wait(max(0,1-(time.monotonic()-begin)))
