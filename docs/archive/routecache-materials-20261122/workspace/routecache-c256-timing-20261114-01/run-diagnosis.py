"""One serial C256 diagnosis, frozen workload and original gateway; no tuning."""
import hashlib,json,os,shutil,socket,sys,time,traceback
from pathlib import Path
R=Path(__file__).resolve().parent;TEAM=R.parent/'routecache-supervisor-20261114-01'
H=R/'harness';sys.path.insert(0,str(H))
import base as c
import audit as a
import capacity
RUNS=R/'runs';RUNTIME=R/'runtime';RUNS.mkdir(exist_ok=False);RUNTIME.mkdir(exist_ok=False)
c.AS=TEAM/'member-validation/attempt-02';c.NATIVE=TEAM/'member-validation/realism-int4-validation';c.TEAM=TEAM;a.T=RUNS
def save(name,x):
 p=R/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
original_setup=c.setup;original_close=c.close;monitors={}
def setup(name,cfg,cache):
 p=original_setup(name,cfg,cache);monitors[str(p['a'])]=capacity.Monitor(p['a']);return p
def close(p,state):
 monitor=monitors.pop(str(p['a']),None)
 if monitor:monitor.close()
 return original_close(p,state)

def run():
 leasepath=TEAM/'integration/c256-timing-userchat-window.json';lease=read(leasepath)
 assert lease['state']=='GRANTED' and lease.get('executor_chat',lease.get('owner_thread'))=='01a1d907-b2b5-7e43-8cdc-d985b0695553'
 assert read(R/'build-result.json')['status']=='PASS_M13_TESTS_AND_BUILD'
 shutil.copy2(H/'B.json',RUNS/'B.json')
 cfg=read(H/'B.json');old=read(TEAM/'member-validation/int4-c256-user01-E02/intake.json')
 assert c.sha(H/'B.json')==old['B_sha256']
 for p in [c.AS/'bin/gateway.exe',c.NATIVE/'bin/shared-gpu.exe',c.AS/'inputs/inputs.jsonl',c.AS/'inputs/labels.jsonl']:
  assert c.sha(p)==old['pins'][str(p)],p
 assert c.sha(H/'profile/qwen38-27b-2xa100-int4.json')==old['runtime_profile_sha256']
 for port in c.PORTS:
  with socket.socket() as s:s.bind(('127.0.0.1',port))
 inputs=[json.loads(s) for s in (c.AS/'inputs/inputs.jsonl').read_text('utf-8').splitlines()]
 labels=[json.loads(s) for s in (c.AS/'inputs/labels.jsonl').read_text('utf-8').splitlines()]
 assert len(inputs)==len(labels)==65536 and shutil.disk_usage(R).free>4*2**30
 started=time.monotonic();c.END=started+900;c.setup=setup;c.close=close
 result=dict(status='RUNNING',request_id='c256-timing-userchat-01',C=256,dispatch_seconds=60,grace_seconds=120,arms=[],order=['D0','D1','G1'],profile_sha256=old['runtime_profile_sha256'],gateway_sha256=old['pins'][str(c.AS/'bin/gateway.exe')],real_GPU='NOT_RUN',formal_score=False)
 lease.update(state='RUNNING_USERCHAT_DIAGNOSIS',diagnosis_root=str(R));leasepath.write_text(json.dumps(lease,ensure_ascii=False,indent=2),encoding='utf-8')
 try:
  for name in result['order']:
   arm=RUNS/name;arm.mkdir();shutil.copytree(H/'profile',arm/'profile')
   for n in ['sample_resources.py','mock_judge.py']:shutil.copy2(H/n,arm/n)
   c.R=arm;c.RUNTIME_ROOT=RUNTIME/name
   c.SIM_BINARY=c.NATIVE/'bin/shared-gpu.exe' if name=='D0' else R/'bin/shared-gpu-trace.exe'
   c.SIM_EXTRA_ARGS=[] if name=='D0' else ['-iteration-trace',str(arm/name[0]/'iterations.jsonl'),'-iteration-trace-cap','50000']
   print(name+' START C256',flush=True)
   report=c.arm(name[0],cfg,inputs,labels);report.update(arm=name,variant=name[0]);a.save(name+'/summary.json',report)
   audited=a.arm(name,inputs,labels);cap=capacity.analyze(arm/name[0]);assert cap['client_peak_inflight']==256 and cap['backend_status_errors']==0
   result['arms'].append(dict(name=name,summary=audited,capacity=cap,sim_binary=str(c.SIM_BINARY),sim_binary_sha256=c.sha(c.SIM_BINARY),trace=name!='D0'))
   save('progress.json',result);print(name+' CLOSED '+json.dumps(dict(n=audited['n'],P99_ms=audited['TTFT_ms']['p99'],RPS=audited['RPS'])),flush=True)
  result['status']='PASS_C256_TIMING_DIAGNOSIS_RAW_COMPLETE'
 except BaseException:
  result.update(status='FAILED_RETAINED',error=traceback.format_exc());print(result['error'],flush=True)
 finally:
  free=[]
  for port in c.PORTS:
   try:
    with socket.socket() as s:s.bind(('127.0.0.1',port));free.append(port)
   except OSError:pass
  result.update(elapsed_seconds=time.monotonic()-started,all_ports_free=free==c.PORTS,ports_free=free,monitors_joined=not monitors)
  save('result.json',result)
  lease=read(leasepath);lease.update(state='RETURNED',diagnostic_result=str(R/'result.json'),all_ports_free=free==c.PORTS,elapsed_seconds=result['elapsed_seconds']);leasepath.write_text(json.dumps(lease,ensure_ascii=False,indent=2),encoding='utf-8')
 return int(result['status']!='PASS_C256_TIMING_DIAGNOSIS_RAW_COMPLETE' or not result['all_ports_free'])
if __name__=='__main__':raise SystemExit(run())
