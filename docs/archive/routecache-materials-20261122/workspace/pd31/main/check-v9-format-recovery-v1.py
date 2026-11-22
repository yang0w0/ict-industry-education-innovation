"""Pure offline correction QA and current-D1 recovery; zero HTTP or load replay."""
import copy,hashlib,importlib.util,json,runpy,subprocess,sys,time
from pathlib import Path
from unittest import mock
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop';read=lambda p:json.loads(Path(p).read_bytes());sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
base=B/'main/final-candidate-v9.json';corr=B/'main/v9-offline-format-correction-v2.json';cs='ff58678bbdbc5488c63f58a21989b965d269876eaf00238653f48db5a8a0e965';assert sha(corr)==cs;c=read(corr)
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
lm=module('format_view',c['helpers']['format_loader_entry']['path']);v=lm.load_view(base,corr,cs);m=module('format_contract',v['policy_contract_entry']['path']);pm=module('resume_preflight',v['resume_preflight_entry']['path'])
f=next(x for x in v['faces'] if x['name']=='D1');r=read(B/'main/formal-runtime-v9-D1.json');cp=read(B/'c/v9-D1-independent-v1-summary.json');identity=m.verify_independent(v,f,r,cp);assert identity['passed'];assert read(B/'main/formal-extra-policy-v9-D1.json')['passed'] is False
protected=[base,corr,B/'c/v9-plan-serialization-supplement-v1.json',Path(f['plan_path']),Path(v['runtime_plan_identities']['D1']['runtime_plan_path']),Path(r['summary_path']),B/'c/v9-D1-independent-v1-summary.json',B/'main/window193-close.json',B/'main/window199-close.json',B/'main/formal-extra-policy-v9-D1.json'];before={str(p):sha(p) for p in protected};cases=[]
def reject(label,fn):
 try:fn()
 except (AssertionError,FileNotFoundError,KeyError) as exc:cases.append(dict(case=label,rejected=True,exception=type(exc).__name__));return
 raise AssertionError('negative accepted: '+label)
rt=Path(v['runtime_plan_identities']['D1']['runtime_plan_path']);writer=Path(v['runtime_plan_identities']['D1']['writer_path']);real_sha=m.sha
alternate=json.dumps(read(rt),ensure_ascii=False,indent=4).encode('utf8');alternate_sha=hashlib.sha256(alternate).hexdigest();assert alternate_sha!=sha(rt)
def injected_hash(target,value,fn):
 with mock.patch.object(m,'sha',side_effect=lambda p:value if Path(p).resolve()==target.resolve() else real_sha(p)):fn()
reject('noncanonical_same_JSON_bytes_SHA',lambda:injected_hash(rt,alternate_sha,lambda:m.verify_independent(v,f,r,cp)))
reject('wrong_actual_runtime_SHA',lambda:injected_hash(rt,'0'*64,lambda:m.verify_independent(v,f,r,cp)))
reject('wrong_actual_writer_SHA',lambda:injected_hash(writer,'0'*64,lambda:m.verify_independent(v,f,r,cp)))
x=copy.deepcopy(v);x['runtime_plan_identities']['D1']['expected_runtime_plan_bytes']+=1
reject('wrong_expected_runtime_bytes_mapping',lambda:m.verify_independent(x,f,r,cp))
reject('cross_face',lambda:m.verify_independent(v,{**f,'name':'D2'},r,cp))
reject('wrong_run',lambda:m.verify_independent(v,f,r,{**cp,'run_id':'old-run'}))
reject('old_series_base',lambda:lm.load_view(B/'main/final-candidate-v8.json',corr,cs))
reject('wrong_correction_SHA',lambda:lm.load_view(base,corr,'0'*64))
real_lread=lm.read;bad=copy.deepcopy(c);bad['serialization_supplement']['sha256']='0'*64
with mock.patch.object(lm,'read',side_effect=lambda p:bad if Path(p).resolve()==corr.resolve() else real_lread(p)):
 reject('wrong_serialization_supplement_SHA',lambda:lm.load_view(base,corr,cs))
x=copy.deepcopy(cp);x['source_after'][0]['sha256']='0'*64
reject('independent_before_after_changed',lambda:m.verify_independent(v,f,r,x))
x=copy.deepcopy(cp)
for rows in (x['source_before'],x['source_after']):next(y for y in rows if y['path'].endswith('audit_formal_raw.py'))['sha256']='0'*64
reject('wrong_original_judge',lambda:m.verify_independent(v,f,r,x))
reject('wrong_current_summary',lambda:m.verify_independent(v,f,{**r,'summary_sha256':'0'*64},cp))
# Deliberately synthetic in-memory unrun O1 metadata exercises the CLI reuse guard;
# no runtime/summary/evidence file is written or treated as real.
wf=next(x for x in v['faces'] if x['name']=='O1');fake_path=B/'main/formal-runtime-v9-O1.json';fake={'runtime_valid':True,'plan_sha256':wf['plan_sha256'],'summary_path':str(B.parent/'pdh901/run/summary.json'),'summary_sha256':'0'*64};orig_bytes=Path.read_bytes
injected=[]
def fake_read(path):
 if path.resolve()==fake_path.resolve():injected.append(True);return json.dumps(fake).encode()
 return orig_bytes(path)
argv=[v['audit_wrapper_entry']['path'],'--series',str(base),'--face','O1','--correction',str(corr),'--correction-sha256',cs,'--reuse-original-D1']
with mock.patch.object(sys,'argv',argv),mock.patch.object(Path,'read_bytes',fake_read),mock.patch('subprocess.run',side_effect=RuntimeError('unexpected work')) as work:
 reject('reuse_D1_flag_for_O1',lambda:runpy.run_path(argv[0],run_name='__main__'))
 assert injected and work.call_count==0
badref=copy.deepcopy(c);badref['recovery_D1']['old_failed_audit']['sha256']='0'*64
reject('changed_original199_reference',lambda:pm.verify(v,badref))
py=[sys.executable,'-X','utf8','-B'];cmds=[py+[v['audit_wrapper_entry']['path'],'--series',str(base),'--face','D1','--correction',str(corr),'--correction-sha256',cs,'--reuse-original-D1'],py+[v['adjudicator_entry']['path'],'--series',str(base),'--checkpoint','D1','--correction',str(corr),'--correction-sha256',cs]];steps=[]
for cmd in cmds:
 rc=subprocess.run(cmd,cwd=R).returncode;steps.append(dict(command=cmd,exit_code=rc));assert rc==0
positive=pm.verify(v,c);assert positive['expected_unrun_faces']==['O1','D2','O2','D3','O3']
for key,path in [('existing_remaining_runtime',fake_path),('existing_remaining_out',Path(read(wf['plan_path'])['out'])),('existing_remaining_launch',B/'main/v9-O1-launch.log'),('existing_remaining_Csummary',B/'c/v9-O1-independent-v1-summary.json')]:
 orig_exists=pm.exists
 with mock.patch.object(pm,'exists',side_effect=lambda p,target=path:True if Path(p).resolve()==target.resolve() else orig_exists(p)):
  reject(key,lambda:pm.verify(v,c))
marker=B/'main/formal-extra-policy-v9-D1-format-v1.json';checkpoint=B/'main/final-series-v9-checkpoint-D1-format-v1.json';orig_read=pm.read
for label,path,key in [('marker_wrong_correction',marker,'validation_correction'),('checkpoint_wrong_correction',checkpoint,'validation_correction'),('marker_wrong_binding',marker,'independent_binding')]:
 data=copy.deepcopy(orig_read(path));data[key]={'passed':True,'sha256':'0'*64}
 with mock.patch.object(pm,'read',side_effect=lambda p,target=path,fake=data:fake if Path(p).resolve()==target.resolve() else orig_read(p)):
  reject(label,lambda:pm.verify(v,c))
assert before=={str(p):sha(p) for p in protected}
for cmd in ([str(B/'bin/structurecheck-preserved.exe'),'-root',str(R)],['git','diff','--check']):
 rc=subprocess.run(cmd,cwd=R).returncode;steps.append(dict(command=cmd,exit_code=rc));assert rc==0
with (B/'main/v9-format-recovery-qa-v1.json').open('x',encoding='utf8') as dest:json.dump(dict(passed=True,zero_HTTP_business_services=True,D1_not_replayed=True,original_files_unchanged=before,validation_correction=v['validation_correction_entry'],positive_D1_binding=identity,pre_activation_preflight=positive,negative_cases=cases,commands=steps,no_O1_admission_until_independent_review=True,created_unix_ns=time.time_ns()),dest,ensure_ascii=False,indent=2)
print(json.dumps(dict(passed=True,negative_cases=len(cases),D1_not_replayed=True,remaining_faces_unrun=True)))
