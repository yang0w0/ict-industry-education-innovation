"""Fresh C32 D/Goff/Gon diagnosis. No product or model change."""
import json,shutil,socket,sys,time,traceback
from pathlib import Path
R=Path(__file__).resolve().parent;TEAM=R.parent/'routecache-supervisor-20261114-01';H=R/'harness';sys.path.insert(0,str(H))
import base as c
import audit as a
import capacity
RUNS=R/'runs';RUNTIME=R/'runtime'
c.AS=TEAM/'member-validation/attempt-02';c.NATIVE=TEAM/'member-validation/realism-int4-validation';c.TEAM=TEAM;a.T=RUNS
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def save(n,x):
 p=R/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
original_setup=c.setup;original_close=c.close;monitors={}
def setup(name,cfg,cache):
 p=original_setup(name,cfg,cache);monitors[str(p['a'])]=capacity.Monitor(p['a']);return p
def close(p,state):
 monitor=monitors.pop(str(p['a']),None)
 if monitor:monitor.close()
 return original_close(p,state)

def run():
 leasepath=TEAM/'integration/c32-userchat-window.json';lease=read(leasepath)
 assert lease['state']=='GRANTED' and lease.get('owner_thread',lease.get('executor_chat'))=='01a1d907-b2b5-7e43-8cdc-d985b0695553'
 request=read(R/'request.json');prepared=read(R/'prepared.json')
 for n,p in prepared['binaries'].items():assert c.sha(R/'bin'/n)==p['sha256']
 old=read(TEAM/'member-validation/int4-c256-user01-E02/intake.json')
 for p in [c.AS/'inputs/inputs.jsonl',c.AS/'inputs/labels.jsonl']:
  assert c.sha(p)==old['pins'][str(p)]
 assert c.sha(H/'profile/qwen38-27b-2xa100-int4.json')==old['runtime_profile_sha256']
 base=read(H/'B.json');off=read(R/'config-off.json');on=read(R/'config-on.json')
 for cfg,enabled in [(off,False),(on,True)]:
  copy=read(R/('config-on.json' if enabled else 'config-off.json'));assert copy['metrics'].pop('latency_phases')=={'enabled':enabled};assert copy==base
 for port in c.PORTS:
  with socket.socket() as s:s.bind(('127.0.0.1',port))
 assert shutil.disk_usage(R).free>5*2**30
 RUNS.mkdir(exist_ok=False);RUNTIME.mkdir(exist_ok=False)
 inputs=[json.loads(s) for s in (c.AS/'inputs/inputs.jsonl').read_text('utf-8').splitlines()];labels=[json.loads(s) for s in (c.AS/'inputs/labels.jsonl').read_text('utf-8').splitlines()];assert len(inputs)==len(labels)==65536
 started=time.monotonic();c.END=started+900;c.setup=setup;c.close=close
 result=dict(status='RUNNING',request_id=request['request_id'],C=32,dispatch_seconds=60,grace_seconds=120,primes_excluded=4,arms=[],order=request['order'],profile_sha256=old['runtime_profile_sha256'],real_GPU='NOT_RUN',formal_score=False)
 lease.update(state='RUNNING_USERCHAT_C32',diagnosis_root=str(R));leasepath.write_text(json.dumps(lease,ensure_ascii=False,indent=2),encoding='utf-8')
 try:
  for name in request['order']:
   arm=RUNS/name;arm.mkdir();cfg=on if name=='G1' else off;save(f'runs/{name}/config.json',cfg)
   shutil.copytree(H/'profile',arm/'profile')
   for n in ['sample_resources.py','mock_judge.py']:shutil.copy2(H/n,arm/n)
   c.R=arm;c.RUNTIME_ROOT=RUNTIME/name;c.SIM_BINARY=R/'bin/shared-gpu-trace.exe';c.GATEWAY_BINARY=R/'bin/gateway-observe.exe'
   c.SIM_EXTRA_ARGS=['-iteration-trace',str(arm/name[0]/'iterations.jsonl'),'-iteration-trace-cap','50000']
   print(name+' START C32 '+('phaseON' if name=='G1' else 'phaseOFF'),flush=True)
   report=c.arm(name[0],cfg,inputs,labels);report.update(arm=name,variant=name[0]);a.save(name+'/summary.json',report)
   audited=a.arm(name,inputs,labels);cap=capacity.analyze(arm/name[0]);assert cap['client_peak_inflight']==32 and cap['backend_status_errors']==0
   result['arms'].append(dict(name=name,summary=audited,capacity=cap,phase_observer=name=='G1'))
   save('progress.json',result);print(name+' CLOSED '+json.dumps(dict(n=audited['n'],P99_ms=audited['TTFT_ms']['p99'],RPS=audited['RPS'])),flush=True)
  result['status']='PASS_C32_RAW_DIAGNOSIS'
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
 return int(result['status']!='PASS_C32_RAW_DIAGNOSIS' or not result['all_ports_free'])
if __name__=='__main__':raise SystemExit(run())
