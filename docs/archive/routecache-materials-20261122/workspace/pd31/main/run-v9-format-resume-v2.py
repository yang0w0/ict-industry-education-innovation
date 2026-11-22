"""Resume only current v9 after verified D1 offline format recovery; never replay D1."""
import argparse,hashlib,importlib.util,json,subprocess,sys,time
from pathlib import Path
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop';read=lambda p:json.loads(Path(p).read_bytes());sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
ap=argparse.ArgumentParser();ap.add_argument('--series',type=Path,required=True);ap.add_argument('--correction',type=Path,required=True);ap.add_argument('--correction-sha256',required=True);a=ap.parse_args();correction=read(a.correction);assert sha(a.correction)==a.correction_sha256;lref=correction['helpers']['format_loader_entry'];assert sha(lref['path'])==lref['sha256'];spec=importlib.util.spec_from_file_location('format_view',lref['path']);lm=importlib.util.module_from_spec(spec);spec.loader.exec_module(lm);s=lm.load_view(a.series,a.correction,a.correction_sha256);assert sha(__file__)==s['dispatcher_entry']['sha256'];sid=s['series_id'];assert sid=='v9'
assert read(B/'protocol.json')['current_service_window']['status']=='closed'
pref=s['resume_preflight_entry'];assert sha(pref['path'])==pref['sha256'];pspec=importlib.util.spec_from_file_location('resume_preflight',pref['path']);pm=importlib.util.module_from_spec(pspec);pspec.loader.exec_module(pm);initial_preflight=pm.verify(s,correction)
for ref in correction['recovery_D1'].values():assert sha(ref['path'])==ref['sha256']
assert read(B/'main/formal-extra-policy-v9-D1-format-v1.json')['passed'] and read(B/'main/final-series-v9-checkpoint-D1-format-v1.json')['faces']['D1']['evidence_valid']
assert read(B/'main/v9-serial-dispatch-result.json')['passed'] is False
remaining=[f for f in s['faces'] if f['name']!='D1'];assert len(remaining)==5
for f in remaining:
 assert not (B/'main'/f"formal-runtime-{sid}-{f['name']}.json").exists() and not Path(read(f['plan_path'])['out']).exists(),'remaining face already ran'
 assert not (B/'main'/f"{sid}-{f['name']}-launch.log").exists(),'no face replay'
rows=[];error=None;py=[sys.executable,'-X','utf8','-B']
def run(label,cmd):
 lp=B/'main'/f'{sid}-{label}-launch.log'
 with lp.open('x',encoding='utf8') as log:rc=subprocess.run(cmd,cwd=R,stdout=log,stderr=subprocess.STDOUT).returncode
 rows.append(dict(label=label,exit_code=rc,command=cmd,launch_log=str(lp)));print(json.dumps(dict(label=label,exit_code=rc)),flush=True);return rc
try:
 for position,f in enumerate(remaining):
  name=f['name'];s=lm.load_view(a.series,a.correction,a.correction_sha256);current_preflight=pm.verify(s,correction,[x['name'] for x in remaining[position:]]);p=read(f['plan_path'])
  assert run(name+'-activate',py+[str(B/'main/activate-formal-face.py'),'--face',name,'--series',str(a.series)])==0
  rc=run(name,py+[str(R/'tests/l3-acceptance'/('perf_day.py' if name[0]=='D' else 'perf_day_native.py')),'--plan',f['plan_path']])
  assert run(name+'-close',py+[str(B/'main/close-formal-face.py'),'--face',name,'--series',str(a.series)])==0
  assert rc==0 and read(B/'main'/f'formal-runtime-{sid}-{name}.json')['runtime_valid']
  ix=next(i for i,x in enumerate(s['faces']) if x['name']==name)
  cmd=py+[str(B/'main/serial-review-window.py'),'--number',str(199+ix),'--group',f'{sid}-{name}-format-independent-1','--estimate-mib','34','--wall-seconds','300','--',*py,s['audit_wrapper_entry']['path'],'--series',str(a.series),'--face',name,'--correction',str(a.correction),'--correction-sha256',a.correction_sha256]
  assert run(name+'-format-audit',cmd)==0
  assert run(name+'-format-adjudicate',py+[s['adjudicator_entry']['path'],'--series',str(a.series),'--checkpoint',name,'--correction',str(a.correction),'--correction-sha256',a.correction_sha256])==0
  checkpoint=read(B/'main'/f'final-series-{sid}-checkpoint-{name}-format-v1.json')
  if name[0]=='O':assert checkpoint['rounds'][-1]['target_qualified'],f'{name} target failure'
 assert checkpoint['objective_achieved']
except BaseException as exc:error=repr(exc)
with (B/'main/v9-format-resume-dispatch-result-v2.json').open('x',encoding='utf8') as dest:json.dump(dict(passed=error is None,error=error,steps=rows,original_D1_not_replayed=True,validation_correction=s['validation_correction_entry'],ended_unix_ns=time.time_ns()),dest,ensure_ascii=False,indent=2)
print(json.dumps(dict(passed=error is None,error=error)),flush=True);sys.exit(0 if error is None else 1)
