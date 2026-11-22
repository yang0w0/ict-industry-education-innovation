"""Execute one frozen series serially; stop on first runtime/audit/target failure."""
import argparse,hashlib,json,subprocess,sys,time
from pathlib import Path
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop'
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,j):
 with Path(p).open('x',encoding='utf8') as f:json.dump(j,f,ensure_ascii=False,indent=2)
a=argparse.ArgumentParser();a.add_argument('--series',type=Path,required=True);a.add_argument('--audit-first-window',type=int,required=True);o=a.parse_args();sp=o.series.resolve();s=read(sp);sid=s['series_id']
assert read(B/'protocol.json')['current_service_window']['status']=='closed'
assert sha(__file__)==s['dispatcher_entry']['sha256']
for key in ('audit_wrapper_entry','policy_contract_entry','guarded_policy_entry','queue_policy_entry','adjudicator_entry'):
 spec=s[key];assert sha(spec['path'])==spec['sha256']
for f in s['faces']:
 assert not (B/'main'/f"formal-runtime-{sid}-{f['name']}.json").exists(),'never replay a closed face'
 assert not (B/'main'/f"{sid}-{f['name']}-launch.log").exists()
save(B/'main'/f'{sid}-serial-dispatch.json',dict(series_path=str(sp),series_sha256=sha(sp),dispatcher_sha256=sha(__file__),audit_first_window=o.audit_first_window,only_frozen_six_faces=True,no_retries=True,created_unix_ns=time.time_ns()))
rows=[];error=None
def run(label,argv):
 lp=B/'main'/f'{sid}-{label}-launch.log';started=time.time_ns()
 with lp.open('x',encoding='utf8') as log:rc=subprocess.run(argv,cwd=R,stdout=log,stderr=subprocess.STDOUT).returncode
 rows.append(dict(label=label,command=argv,exit_code=rc,launch_log=str(lp),started_unix_ns=started,ended_unix_ns=time.time_ns()))
 print(json.dumps(dict(label=label,exit_code=rc)),flush=True);return rc
py=[sys.executable,'-X','utf8','-B']
try:
 for ix,f in enumerate(s['faces']):
  name=f['name'];plan=read(f['plan_path'])
  assert sha(sp)==read(B/'main'/f'{sid}-serial-dispatch.json')['series_sha256']
  for key in ('dispatcher_entry','audit_wrapper_entry','policy_contract_entry','guarded_policy_entry','queue_policy_entry','adjudicator_entry'):
   spec=s[key];assert sha(spec['path'])==spec['sha256']
  assert run(name+'-activate',py+[str(B/'main/activate-formal-face.py'),'--face',name,'--series',str(sp)])==0
  runtime_rc=run(name,py+[str(R/'tests/l3-acceptance'/('perf_day.py' if name.startswith('D') else 'perf_day_native.py')),'--plan',f['plan_path']])
  assert run(name+'-close',py+[str(B/'main/close-formal-face.py'),'--face',name,'--series',str(sp)])==0
  receipt=read(B/'main'/f'formal-runtime-{sid}-{name}.json')
  assert runtime_rc==0 and receipt['runtime_valid'],f'{name} runtime invalid; retain partials and stop'
  prefix=B/'c'/f'{sid}-{name}-independent-v1'
  cmd=py+[str(B/'main/serial-review-window.py'),'--number',str(o.audit_first_window+ix),'--group',f'{sid}-{name}-independent-1','--estimate-mib','34','--wall-seconds','300','--',*py,s['audit_wrapper_entry']['path'],'--series',str(sp),'--face',name]
  assert run(name+'-audit',cmd)==0,f'{name} audit execution failed'
  c=read(str(prefix)+'-summary.json');assert c['passed'],f'{name} independent invalid'
  assert run(name+'-adjudicate',py+[s['adjudicator_entry']['path'],'--series',str(sp),'--checkpoint',name])==0
  checkpoint=read(B/'main'/f'final-series-{sid}-checkpoint-{name}.json')
  if name.startswith('O'):assert checkpoint['rounds'][-1]['target_qualified'],f'{name} performance target failed'
 assert checkpoint['objective_achieved'] is True
except BaseException as exc:error=repr(exc)
save(B/'main'/f'{sid}-serial-dispatch-result.json',dict(passed=error is None,error=error,steps=rows,all_failures_retained=True,ended_unix_ns=time.time_ns()))
print(json.dumps(dict(series=sid,passed=error is None,error=error)),flush=True);sys.exit(0 if error is None else 1)
