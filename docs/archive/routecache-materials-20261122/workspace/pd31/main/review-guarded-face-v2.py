"""One serial offline source+guarded+queue audit; no service or HTTP."""
import argparse,hashlib,importlib.util,json,subprocess,sys,time
from pathlib import Path
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop'
read=lambda p:json.loads(Path(p).read_bytes());sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
a=argparse.ArgumentParser();a.add_argument('--series',type=Path,required=True);a.add_argument('--face',required=True);o=a.parse_args();s=read(o.series);sid=s['series_id'];f=next(x for x in s['faces'] if x['name']==o.face);p=read(f['plan_path']);r=read(B/'main'/f'formal-runtime-{sid}-{o.face}.json')
assert sha(f['plan_path'])==f['plan_sha256']==r['plan_sha256'] and r['runtime_valid']
for key in ('independent_entry','guarded_policy_entry','queue_policy_entry','policy_contract_entry'):
 spec=s[key];assert sha(spec['path'])==spec['sha256']
prefix=B/'c'/f'{sid}-{o.face}-independent-v1';guard=B/'c'/f'{sid}-{o.face}-guarded-pool-metadata-v1.json';queue=B/'b'/f"{f['run_id']}-gateway-queue-attempt-1.json";py=[sys.executable,'-X','utf8','-B'];rows=[]
cmds=[py+[s['independent_entry']['path'],'--batch',p['out'],'--out-prefix',str(prefix),'--output-limit-bytes','33554432']]
if o.face.startswith('O'):
 cmds += [py+[s['guarded_policy_entry']['path'],'--summary',r['summary_path'],'--summary-sha256',r['summary_sha256'],'--plan',f['plan_path'],'--plan-sha256',f['plan_sha256'],'--out',str(guard)],py+[s['queue_policy_entry']['path'],'--run-root',p['budget_root'],'--formal-count','14400','--summary-sha256',r['summary_sha256'],'--plan-sha256',f['plan_sha256'],'--out',str(queue)]]
error=None;extra=None;binding=None
try:
 for cmd in cmds:
  rc=subprocess.run(cmd,cwd=R).returncode;rows.append(dict(command=cmd,exit_code=rc));assert rc==0
 spec=importlib.util.spec_from_file_location('guarded_face_contract',s['policy_contract_entry']['path']);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 binding=m.verify_independent(s,f,r,read(str(prefix)+'-summary.json'))
 if o.face.startswith('O'):extra=m.verify(s,f,r,guard,queue)
 for key in ('independent_entry','guarded_policy_entry','queue_policy_entry','policy_contract_entry'):
  spec=s[key];assert sha(spec['path'])==spec['sha256']
except BaseException as exc:error=repr(exc)
with (B/'main'/f'formal-extra-policy-{sid}-{o.face}.json').open('x',encoding='utf8') as dest:json.dump(dict(passed=error is None,error=error,steps=rows,extra_policy=extra,independent_binding=binding,plan_sha256=f['plan_sha256'],summary_sha256=r['summary_sha256'],created_unix_ns=time.time_ns()),dest,ensure_ascii=False,indent=2)
sys.exit(0 if error is None else 1)
